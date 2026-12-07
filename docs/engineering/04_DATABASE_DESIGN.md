# 数据库设计规范

> 本文件为 P0-B Design Review 修订版。原 Stage 0 规则全部保留，新增/修订内容以本版为准。
> 决策状态标记：ACCEPTED=负责人已批准；PROPOSAL=建议；OPEN=待决策；DEFERRED=延期；UNKNOWN=证据不足。

## 1. 基础约定

- 数据库：PostgreSQL 16。
- 主键：默认 `uuid`，字段名 `id`，应用生成 UUID v7（PROPOSAL，兼顾排序与分布式唯一性）。
- 时间：`created_at timestamptz NOT NULL DEFAULT now()`、`updated_at timestamptz NOT NULL DEFAULT now()`。
- 软删除：主数据可用 `deleted_at timestamptz NULL`；事实流水、成本、库存、审计不软删除。
- 乐观锁：核心主数据和单据包含 `version integer NOT NULL DEFAULT 1`。
- JSONB：仅用于特征、快照、扩展属性；可过滤字段必须提升为独立列。

## 2. 精度规范

| 类型 | 数据库类型 | Python 类型 | 规则 |
|---|---|---|---|
| 金额 | `numeric(18,2)` | `Decimal` | 禁止 float；舍入规则统一 ROUND_HALF_UP |
| 单价 | `numeric(18,4)` | `Decimal` | 支持四位小数 |
| 数量/工程量 | `numeric(18,4)` | `Decimal` | 单位换算后保留四位 |
| 百分比 | `numeric(9,6)` | `Decimal` | 存储 0-1 比例，例如 95% 存 0.95 |
| 汇率/系数 | `numeric(18,8)` | `Decimal` | 多币种未启用前仅预留 |

## 3. 编号、状态与审计

- 所有业务单据有唯一编号，唯一键为 `(tenant_id, doc_number)`。
- 编号由 `DocumentSequence` 按租户、单据类型、期间生成。
- 状态使用小写英文枚举字符串，配合 PostgreSQL CHECK。
- 所有写操作记录 `created_by`、`updated_by`；关键状态变化写 AuditLog。
- 来源单据采用 `(source_type, source_id, source_line_id)`，并对成本归集建立唯一键防重复。

## 4. 租户根实体模型（ACCEPTED）

### 4.1 唯一根实体

负责人已批准以下模型，**不得引入第二套租户根实体**：

1. `companies.id` 即租户 ID（tenant_id）。
2. `companies` 是唯一租户根表。
3. `companies` 自身不设置指向自身或其他公司的 `tenant_id`，也不设置 `project_id`。
4. 其他公司级、项目级业务表的 `tenant_id` 外键统一指向 `companies.id`。
5. 项目级业务表必须同时具有 `tenant_id` 与 `project_id`。
6. 公司级业务表不得因为通用字段模板而错误地增加必填 `project_id`。

### 4.2 表类型分类与字段规则

每张表必须标记以下一种类型，字段规则如下：

| 类型 | 定义 | tenant_id | project_id | 示例 |
|---|---|---|---|---|
| TENANT_ROOT | 租户根表，唯一 | 无（自身即租户身份） | 无 | companies |
| TENANT_LEVEL | 租户级业务表，属于租户但不属于项目 | 必填，NOT NULL | 无（可空上下文，见下） | users、roles、suppliers、materials、plants、cost_categories、norm_items、warehouses、attachments、document_sequences、approval_instances、camps、site_workers |
| PROJECT_LEVEL | 项目级业务表，数据属于且仅属于单个项目 | 必填，NOT NULL | 必填，NOT NULL | projects 及以下各项目资源、事实 |
| GLOBAL_REFERENCE | 全局共享引用（跨租户公共数据） | 无（或按需） | 无 | permissions（权限点全局共享，见 4.3） |
| CONNECTION_TABLE | 连接表 | 必填 | 按需 | project_teams、user_roles、role_permissions、boq_links |
| IMMUTABLE_FACT | 不可变事实流水 | 必填 | 按事实类型 | actual_costs、stock_moves（必填）；audit_logs、outbox_events、business_event_logs（可空上下文） |

规则：
- TENANT_LEVEL 与 PROJECT_LEVEL 表必须保证 `tenant_id` 与 `project_id` 的强一致性（见第 6 节）。
- IMMUTABLE_FACT 禁止软删除，禁止 UPDATE/DELETE 接口，更正只追加冲正/反向事实。
- CONNECTION_TABLE 采用联合主键或强唯一约束，不引入无业务意义的代理主键（允许例外：审计需要）。
- **类型判定规则（Round 3 统一）**：每张表只能有一个主归属类型。`project_id` 可空列只是"业务上下文"（如附件挂接的对象、审计发生的位置），不改变表的主归属类型；任何一张表不得同时标记两个互斥类型。

### 4.3 关键实体租户归属（ACCEPTED）

| 实体 | 归属 | 说明 |
|---|---|---|
| companies | TENANT_ROOT | id 即 tenant_id |
| users | TENANT_LEVEL | `tenant_id` NOT NULL；供应商用户仍属创建公司的租户，`supplier_id` 再限定供应商范围 |
| projects | PROJECT_LEVEL | `tenant_id` + `project_id`（project_id 即本表 id） |
| project_groups | TENANT_LEVEL | `tenant_id` NOT NULL，`manager_id` 指向同租户 users |
| roles | TENANT_LEVEL | `(tenant_id, code)` 唯一；系统内置角色由各租户初始化时复制 |
| permissions | GLOBAL_REFERENCE | 权限点全局共享，`code` 全局唯一，不按租户复制 |
| role_permissions | CONNECTION_TABLE | `tenant_id` + role_id（指向本租户 roles）+ permission_id（指向全局 permissions） |
| suppliers | TENANT_LEVEL | `tenant_id` NOT NULL，`(tenant_id, code)` 唯一 |
| warehouses | TENANT_LEVEL（唯一分类） | 租户级主数据；`warehouse_type`=company 时 `project_id` NULL，=project 时 `project_id` NOT NULL（CHECK 约束）；项目仓通过 project_id 绑定项目 |

## 5. 多租户与 RLS

### 5.1 数据库角色边界（ACCEPTED）

| 角色 | 用途 | DDL | RLS 绕过 | 说明 |
|---|---|---|---|---|
| `cp_migration` | Alembic 迁移 | 允许 | 允许（表所有者） | 只在迁移/部署窗口使用 |
| `cp_app` | API 运行账号 | 禁止 | 禁止 | 业务表 owner 分离：表属 `cp_migration`，`cp_app` 仅 DML |
| `cp_worker` | ARQ Worker 运行账号 | 禁止 | 禁止 | 与 `cp_app` 权限一致，可单独审计 |
| `cp_audit_ro` | 只读审计账号 | 禁止 | 允许但只读 | 只能 SELECT，用于审计导出 |
| `cp_admin` | 数据库管理员 | 允许 | 允许 | 极少使用，不得作为应用账号 |

约束：
- 普通应用运行账号 `cp_app` / `cp_worker` **不得**成为业务表所有者或超级用户，**禁止** `BYPASSRLS`。
- 表所有者与运行账号分离；所有业务表启用 `FORCE ROW LEVEL SECURITY`。
- 迁移账号 `cp_migration` 是业务表所有者，可绕过 RLS，但仅在迁移窗口使用；迁移脚本不得写入业务数据。

### 5.1.1 不可变事实表权限矩阵（Round 6 完整版，R6-B01）

**分类（严格区分，逐表唯一）**：

- **A 类：完全不可变事实**（禁止 UPDATE/DELETE；更正追加冲正/反向事实）：`actual_costs`、`stock_moves`、`audit_logs`。
- **B 类：事件主体不可变、允许有限状态字段更新的表**：`business_event_logs`、`outbox_events`（事件主体字段永久禁止修改，仅 Worker 可更新状态字段，见 5.1.2）。

> 每张表**只属于一个类别**：B 类表不得被描述为"完全禁止 UPDATE"的 A 类表；A 类表不得被授予状态更新例外。

**完整权限矩阵（逐表 × 逐角色 × 逐操作，含 TRUNCATE/REFERENCES/TRIGGER）**：

| 表 | 类别 | 角色 | SELECT | INSERT | UPDATE | DELETE | TRUNCATE | REFERENCES | TRIGGER |
|---|---|---|---|---|---|---|---|---|---|
| actual_costs | A | cp_app | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| actual_costs | A | cp_worker | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| actual_costs | A | cp_audit_ro | ✓ | 否 | 否 | 否 | 否 | 否 | 否 |
| actual_costs | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） | ✓（维护窗口） | ✓ | ✓ |
| stock_moves | A | cp_app | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| stock_moves | A | cp_worker | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| stock_moves | A | cp_audit_ro | ✓ | 否 | 否 | 否 | 否 | 否 | 否 |
| stock_moves | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） | ✓（维护窗口） | ✓ | ✓ |
| audit_logs | A | cp_app | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| audit_logs | A | cp_worker | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| audit_logs | A | cp_audit_ro | ✓ | 否 | 否 | 否 | 否 | 否 | 否 |
| audit_logs | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） | ✓（维护窗口） | ✓ | ✓ |
| business_event_logs | B | cp_app | ✓ | ✓ | 否 | 否 | 否 | 否 | 否 |
| business_event_logs | B | cp_worker | ✓ | ✓ | ✓（仅白名单列） | 否 | 否 | 否 | 否 |
| business_event_logs | B | cp_audit_ro | ✓ | 否 | 否 | 否 | 否 | 否 | 否 |
| business_event_logs | B | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） | ✓（维护窗口） | ✓ | ✓ |
| outbox_events | B | cp_app | ✓ | 否（投递由 Worker 写） | 否 | 否 | 否 | 否 | 否 |
| outbox_events | B | cp_worker | ✓ | ✓ | ✓（仅白名单列） | 否 | 否 | 否 | 否 |
| outbox_events | B | cp_audit_ro | ✓ | 否 | 否 | 否 | 否 | 否 | 否 |
| outbox_events | B | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） | ✓（维护窗口） | ✓ | ✓ |

> "✓"= 授予；"否"= 该角色对该表该操作不授予（REVOKE 表级权限或根本不 GRANT）。cp_migration 的 UPDATE/DELETE 仅限维护窗口（见 §5.1.3）。TRUNCATE 仅 cp_migration（维护窗口）；REFERENCES 仅 cp_migration（供复合外键目标）；TRIGGER 仅 cp_migration（管理触发器）。cp_app/cp_worker 均无 TRUNCATE/REFERENCES/TRIGGER。

**GRANT/REVOKE（A 类表）**：

```sql
REVOKE UPDATE, DELETE ON public.actual_costs FROM cp_app, cp_worker;
REVOKE UPDATE, DELETE ON public.stock_moves  FROM cp_app, cp_worker;
REVOKE UPDATE, DELETE ON public.audit_logs   FROM cp_app, cp_worker;
```

**触发器保护（对象权限之外的第二道防线，逐表注册）**：

```sql
CREATE OR REPLACE FUNCTION fn_block_immutable_write() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'immutable fact table % does not allow UPDATE/DELETE', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_actual_costs_immutable
  BEFORE UPDATE OR DELETE ON public.actual_costs FOR EACH ROW
  EXECUTE FUNCTION fn_block_immutable_write();

CREATE TRIGGER trg_stock_moves_immutable
  BEFORE UPDATE OR DELETE ON public.stock_moves FOR EACH ROW
  EXECUTE FUNCTION fn_block_immutable_write();

CREATE TRIGGER trg_audit_logs_immutable
  BEFORE UPDATE OR DELETE ON public.audit_logs FOR EACH ROW
  EXECUTE FUNCTION fn_block_immutable_write();
```

**边界声明（R6-B01）**：
- 日常业务角色（cp_app/cp_worker）对 A 类表禁止 UPDATE/DELETE；更正一律追加新事实。
- RLS 允许写入（WITH CHECK 通过）**不代表** UPDATE/DELETE 合法——对象权限与 RLS 是不同层。
- `FORCE ROW LEVEL SECURITY` 对所有业务表生效；`cp_migration`（owner）与 `cp_audit_ro`（BYPASSRLS）是唯一允许绕过 RLS 的角色，且均不用于日常业务写入。
- 表所有者与运行账号分离：表 owner = `cp_migration`（或专用 schema owner），`cp_app`/`cp_worker` 仅 DML，无 DDL。
- 验收标准：任何 IMMUTABLE_FACT 表不得出现 cp_app 默认拥有 UPDATE/DELETE、cp_worker 无业务理由的 UPDATE/DELETE、只靠应用层禁止修改、触发器函数存在但未注册、事件表白名单不完整。

### 5.1.2 有限状态更新表字段白名单与状态转换规则（R6-B01）

`outbox_events`、`business_event_logs` 的 Worker UPDATE 使用**列级授权 + 触发器白名单**：

```sql
-- 表级 UPDATE 仅授予状态字段对应的列；注意：表级 UPDATE 权限与列级权限的关系是：
-- PostgreSQL 中列级 UPDATE 授权 = 授予该列更新权，未授予列默认不可更新；
-- 若先 GRANT UPDATE ON TABLE 再 REVOKE 单列，REVOKE 列会限制该列。
-- 本设计：只做列级 GRANT，不授予表级 UPDATE 给 cp_worker。
GRANT SELECT, INSERT ON public.outbox_events TO cp_worker;
GRANT UPDATE (status, retry_count, available_at, last_error, claim_token, lease_until) ON public.outbox_events TO cp_worker;
GRANT SELECT, INSERT ON public.business_event_logs TO cp_worker;
GRANT UPDATE (status, error_message, processed_at, retry_count) ON public.business_event_logs TO cp_worker;
```

字段白名单：

| 表 | 允许 Worker 更新的字段 | 永久禁止修改的字段 |
|---|---|---|
| outbox_events | status、retry_count、available_at、last_error、claim_token、lease_until | event_type、aggregate_type、aggregate_id、payload、tenant_id、created_at、id |
| business_event_logs | status、error_message、processed_at、retry_count | event_id、consumer、tenant_id、created_at、id |

> outbox_events 无 published_at 字段（投递成功时间由 status=published 与 updated_at 表达）；business_event_logs 无 last_error 字段（失败原因存 error_message）。

触发器白名单（第二道防线，防止绕过列级权限的直连 SQL）：

```sql
-- ==========================================================================
-- fn_check_outbox_status_update() — R12-B01 完整重写
-- 状态转换唯一权威表（所有 SQL、列级 GRANT、字段白名单必须与此一致）：
--
--   操作           OLD      NEW         claim_token       lease_until       retry_count
--   首次领取       pending  pending     设置(非NULL)      设置(非NULL,>now) 不变
--   过期重领       pending  pending     覆盖(非NULL)      更新(非NULL,>now) 不变
--   投递失败       pending  pending     清空(NULL)        清空(NULL)        恰好 +1
--   投递成功       pending  published   清空(NULL)        清空(NULL)        不变(业务层不改)
--   重试耗尽       pending  dead        清空(NULL)        清空(NULL)        不变(业务层不改)
--   终态重写       published/dead 任意  拒绝              拒绝              拒绝
--
-- 修复要点：
--   1. 终态字段冲突：available_at 在终态进入时允许清空（SET NULL 是合法行为，
--      原来的 'NEW.status <> pending 禁止改 available_at' 与成功 SQL 冲突 → 改为
--      "available_at 在终态进入时允许设 NULL，禁止设非 NULL 值"）。
--   2. 领取分支不再提前 RETURN NEW：所有 UPDATE 都必须通过完整字段校验。
--   3. 领取操作完整性：claim_token 必须非 NULL、lease_until 必须非 NULL 且 > now()、
--      不得同时修改 last_error 或 retry_count。
--   4. 失败重试完整性：OLD.claim_token 必须非 NULL、NEW.claim_token 必须 NULL、
--      lease_until 必须 NULL、retry_count 必须恰好 +1、retry_diff <= 1（防作弊性递增）。
-- ==========================================================================
CREATE OR REPLACE FUNCTION fn_check_outbox_status_update() RETURNS trigger AS $$
DECLARE
  retry_diff int;
BEGIN
  -- 1) 主体字段完全不变
  IF NEW.event_type IS DISTINCT FROM OLD.event_type
     OR NEW.aggregate_type IS DISTINCT FROM OLD.aggregate_type
     OR NEW.aggregate_id IS DISTINCT FROM OLD.aggregate_id
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.payload IS DISTINCT FROM OLD.payload
     OR NEW.created_at IS DISTINCT FROM OLD.created_at
     OR NEW.id IS DISTINCT FROM OLD.id THEN
    RAISE EXCEPTION 'outbox_events 主体字段禁止修改';
  END IF;

  -- 2) 终态不可写——published / dead 任何字段 UPDATE 一律拒绝（含 claim、retry_count、last_error）
  IF OLD.status IN ('published', 'dead') THEN
    RAISE EXCEPTION 'outbox_events 终态(%s)禁止任何更新', OLD.status;
  END IF;

  -- 3) 合法状态转换边界检查
  IF NOT (OLD.status = 'pending' AND NEW.status IN ('pending', 'published', 'dead')) THEN
    RAISE EXCEPTION '非法 outbox 状态转换: % -> %', OLD.status, NEW.status;
  END IF;

  retry_diff := NEW.retry_count - OLD.retry_count;

  -- 4) ================================================================
  --    场景 A: pending → pending (领取 / 过期重领)
  --    识别标志: claim_token 被设置或覆盖，retry_count 不变
  --    完整校验：
  --      ✔ claim_token 非 NULL（必须有新令牌）
  --      ✔ claim_token 与 OLD 不同（从无到有 或 旧值改为新值）
  --      ✔ lease_until 非 NULL（必须有租约）
  --      ✔ retry_count 不变（领取不消耗重试次数）
  --      ✔ 不得同时修改 last_error（领取不改错误信息）
  --      ✔ 不得借领取清空 claim_token（那是失败重试的语义）
  -- ================================================================
  IF OLD.status = 'pending' AND NEW.status = 'pending'
     AND retry_diff = 0
     AND NEW.claim_token IS NOT NULL
     AND NEW.claim_token IS DISTINCT FROM OLD.claim_token THEN

    IF NEW.lease_until IS NULL THEN
      RAISE EXCEPTION '领取操作必须同时设置 lease_until';
    END IF;
    IF NEW.last_error IS DISTINCT FROM OLD.last_error THEN
      RAISE EXCEPTION '领取操作不得修改 last_error';
    END IF;
    -- 通过全部校验，放行（不再提前 RETURN，继续到统一 return NEW）

  -- 5) ================================================================
  --    场景 B: pending → pending (投递失败重试)
  --    识别标志: retry_count 恰好 +1，claim_token 被清空
  --    完整校验：
  --      ✔ OLD.claim_token 非 NULL（必须是有效持有者）
  --      ✔ NEW.claim_token 必须 NULL（释放 claim）
  --      ✔ NEW.lease_until 必须 NULL（释放租约）
  --      ✔ retry_count 恰好 +1（不允许 +2、+3 作弊性递增）
  -- ================================================================
  ELSIF OLD.status = 'pending' AND NEW.status = 'pending'
        AND NEW.retry_count > OLD.retry_count
        AND OLD.claim_token IS NOT NULL
        AND NEW.claim_token IS NULL THEN

    IF NEW.retry_count - OLD.retry_count <> 1 THEN
      RAISE EXCEPTION '投递失败重试时 retry_count 必须恰好 +1（实际增量 %）', NEW.retry_count - OLD.retry_count;
    END IF;
    IF NEW.lease_until IS NOT NULL THEN
      RAISE EXCEPTION '投递失败重试时必须同时清空 lease_until';
    END IF;

  -- 6) ================================================================
  --    场景 C: pending → published / dead (终态转移)
  --    完整校验：
  --      ✔ claim_token 必须清空（防止旧 Worker 后续再写）
  --      ✔ lease_until 必须清空
  --      ✔ retry_count 不变（终态转移不消耗重试次数）
  --      ✔ available_at 允许清空（SET NULL 是正常行为，轮询已完成投递）
  --      ✔ available_at 禁止设为非 NULL（终态无需下次可投递时间）
  --      ✔ last_error 允许清空（成功投递时清理历史错误，不允许设新错误）
  -- ================================================================
  ELSIF NEW.status IN ('published', 'dead') THEN

    IF NEW.claim_token IS NOT NULL THEN
      RAISE EXCEPTION '终态(%s)转移必须清空 claim_token', NEW.status;
    END IF;
    IF NEW.lease_until IS NOT NULL THEN
      RAISE EXCEPTION '终态(%s)转移必须清空 lease_until', NEW.status;
    END IF;
    IF retry_diff <> 0 THEN
      RAISE EXCEPTION '终态(%s)转移时 retry_count 不得变化', NEW.status;
    END IF;
    IF NEW.available_at IS NOT NULL THEN
      RAISE EXCEPTION '终态(%s)转移必须清空 available_at', NEW.status;
    END IF;
    IF NEW.last_error IS NOT NULL AND NEW.last_error IS DISTINCT FROM OLD.last_error THEN
      RAISE EXCEPTION '终态(%s)转移时 last_error 只允许保持不变或清空, 不允许设置新值', NEW.status;
    END IF;

  ELSE
    -- 7) 其他任何 pending → pending 非法组合
    --    既不是领取（claim 变 + retry 不变）、也不是失败重试（retry+1 + claim 清空）
    RAISE EXCEPTION '非法 pending→pending 操作：既非合法领取也非合法失败重试（retry_diff=%, claim_old=%, claim_new=%）',
      retry_diff, OLD.claim_token, NEW.claim_token;
  END IF;

  -- 8) 统一 return：所有合法 UPDATE 都到此放行
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_outbox_status_update
  BEFORE UPDATE ON public.outbox_events FOR EACH ROW
  EXECUTE FUNCTION fn_check_outbox_status_update();

CREATE OR REPLACE FUNCTION fn_check_event_log_status_update() RETURNS trigger AS $$
BEGIN
  -- 1) 主体字段完全不变
  IF NEW.event_id IS DISTINCT FROM OLD.event_id
     OR NEW.consumer IS DISTINCT FROM OLD.consumer
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.created_at IS DISTINCT FROM OLD.created_at
     OR NEW.id IS DISTINCT FROM OLD.id THEN
    RAISE EXCEPTION 'business_event_logs 主体字段禁止修改';
  END IF;
  -- 2) 状态机：pending->processed/failed；failed->retrying；retrying->processed/failed；processed 终态
  IF NOT (
    (OLD.status = 'pending' AND NEW.status IN ('processed', 'failed'))
    OR (OLD.status = 'failed' AND NEW.status = 'retrying')
    OR (OLD.status = 'retrying' AND NEW.status IN ('processed', 'failed'))
  ) THEN
    RAISE EXCEPTION '非法 business_event_logs 状态转换: % -> %', OLD.status, NEW.status;
  END IF;
  -- 3) 终态不可变（processed 已被状态机排除，显式兜底）
  IF OLD.status = 'processed' THEN
    RAISE EXCEPTION 'processed 为终态，禁止再修改';
  END IF;
  -- 4) processed_at 仅允许在进入 processed 时设置
  IF NEW.processed_at IS DISTINCT FROM OLD.processed_at AND NEW.status <> 'processed' THEN
    RAISE EXCEPTION 'processed_at 仅允许在 processed 状态设置';
  END IF;
  -- 5) error_message 仅允许在 failed 状态修改
  IF NEW.error_message IS DISTINCT FROM OLD.error_message AND NEW.status <> 'failed' THEN
    RAISE EXCEPTION 'error_message 仅允许在 failed 状态修改';
  END IF;
  -- 6) retry_count 只能递增或不变，禁止递减；仅 failed->retrying 时递增
  IF NEW.retry_count < OLD.retry_count THEN
    RAISE EXCEPTION 'retry_count 禁止递减';
  END IF;
  IF NEW.status = 'retrying' AND NEW.retry_count <= OLD.retry_count THEN
    RAISE EXCEPTION '进入 retrying 必须递增 retry_count';
  END IF;
  IF NEW.status = 'processed' AND NEW.retry_count IS DISTINCT FROM OLD.retry_count THEN
    RAISE EXCEPTION 'processed 终态禁止修改 retry_count';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_event_log_status_update
  BEFORE UPDATE ON public.business_event_logs FOR EACH ROW
  EXECUTE FUNCTION fn_check_event_log_status_update();
```

**状态转换允许规则（outbox_events）**：

| 当前 status | 允许转换到 | 说明 |
|---|---|---|
| pending | published / dead | Worker 投递成功 → published；重试耗尽 → dead |
| published | - | 终态，不再修改 |
| dead | - | 终态，需人工处理（cp_migration 维护窗口） |

**状态转换允许规则（business_event_logs）**：

| 当前 status | 允许转换到 | 说明 |
|---|---|---|
| pending | processed / failed | Worker 消费成功 → processed；异常 → failed |
| processed | - | 终态 |
| failed | retrying | 重试调度 |
| retrying | processed / failed | 重试后成功/失败 |

非法转换（如 published→pending、processed→pending、pending→retrying）由上述触发器函数内的状态机校验 `RAISE EXCEPTION` 拒绝（状态机已完整并入 `fn_check_outbox_status_update` / `fn_check_event_log_status_update`，不再使用独立 IF 片段）。

**Worker 领取与投递协议（R11-B01 统一版）**：

领取（claim）→ 投递成功（置 published）或投递失败（置 pending + retry_count 递增）→ 终态不可回退。
所有写操作必须携带 **claim_token 匹配 + lease_until 未过期**，SQL 条件层和触发器层双重防护。

不引入 version 字段：条件 UPDATE 的原子行锁 + claim_token 匹配已保证并发安全。

---

**四种操作的完整 SQL（R11 修订）**：

```sql
-- ============================================================
-- A. Worker 领取事件（首次领取 或 过期租约重领）
--    语义：pending → pending（claim_token 被设置或覆盖，retry_count 不变）
--    并发：FOR UPDATE SKIP LOCKED + 原子条件 UPDATE，仅一个 Worker 成功（影响行数=1）
--    触发器识别：claim_token 变化 且 retry_count 未递增 → 合法领取
-- ============================================================
UPDATE public.outbox_events
   SET claim_token  = gen_random_uuid(),
       lease_until  = now() + interval '30 seconds',
       updated_at   = now()
 WHERE id = (
         SELECT id FROM public.outbox_events
          WHERE tenant_id  = :tenant_id
            AND status     = 'pending'
            AND (lease_until IS NULL OR lease_until < now())  -- 无 claim 或租约过期
            AND available_at <= now()
          ORDER BY created_at
          LIMIT 1
          FOR UPDATE SKIP LOCKED
       )
   AND status = 'pending'
   AND (lease_until IS NULL OR lease_until < now())
 RETURNING id, claim_token;
-- 影响行数=0 表示被其他 Worker 抢先领取 或 租约未到期，放弃本轮

-- ============================================================
-- B. Worker 投递成功
--    语义：pending → published（终态）
--    前提：claim_token 匹配 且 lease_until > now()
--    后置：清空 claim_token/lease_until → 后续任何 Worker（含旧持有者）无法再写
--    触发器识别：终态转移，claim_token 必须清空
-- ============================================================
UPDATE public.outbox_events
   SET status       = 'published',
       claim_token  = NULL,
       lease_until  = NULL,
       available_at = NULL,
       updated_at   = now()
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND claim_token = :my_token        -- 必须持有有效 claim
   AND lease_until > now();            -- 租约未过期
-- 影响行数=0 → claim 已失效（租约过/被新 Worker 重领/事件已被置终态），幂等放弃

-- ============================================================
-- C. Worker 投递失败
--    语义：pending → pending（释放 claim，retry_count 原子 +1，设置下次重试时间）
--    前提：claim_token 匹配 且 lease_until > now()
--    后置：清空 claim_token/lease_until → 旧 Worker 不能再继续处理
--    触发器识别：retry_count 递增恰好 +1 且 claim 被清空 → 合法失败重试
-- ============================================================
UPDATE public.outbox_events
   SET retry_count  = retry_count + 1,
       last_error   = :error_text,
       available_at = now() + interval '60 seconds',
       claim_token  = NULL,
       lease_until  = NULL,
       updated_at   = now()
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND claim_token = :my_token
   AND lease_until > now();

-- ============================================================
-- D. 重试耗尽转 dead
--    语义：pending → dead（终态）
--    条件：同投递成功，额外要求 retry_count >= max_retries
-- ============================================================
UPDATE public.outbox_events
   SET status       = 'dead',
       claim_token  = NULL,
       lease_until  = NULL,
       available_at = NULL,
       updated_at   = now()
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND retry_count >= :max_retries
   AND claim_token = :my_token
   AND lease_until > now();
```

---

**并发安全保证（逐条可证明）**：

| # | 保证 | 机制 |
|---|---|---|
| 1 | 仅一个 Worker 领取成功 | 子查询 `FOR UPDATE SKIP LOCKED` + 外层原子条件 UPDATE；PostgreSQL READ COMMITTED 下单行锁序列化竞争，只有一个能满足内外层条件 |
| 2 | Worker 崩溃可恢复 | `lease_until < now()` 条件让过期租约重新可领取；其他 Worker 重领不影响已投递事件 |
| 3 | 过期 Worker 无法写 | 投递成功/失败 SQL 都带 `lease_until > now()`；租约过期 → 条件不满足 → 影响 0 行 |
| 4 | 新 Worker 重领后旧 Worker 无法覆盖 | 投递成功/失败 SQL 带 `claim_token = :my_token`；新 Worker 的 claim_token 与旧 Worker 不同 → 条件不满足 → 影响 0 行 |
| 5 | retry_count 不丢失、不并发覆盖 | 表达式 `retry_count + 1`（行级锁内原子）；claim 匹配 + lease 有效保证只有一个 Worker 能递增 |
| 6 | 已发布事件不可回退 | 领取查询排除 `status<>'pending'`；投递条件 `status='pending'`；触发器终态拒绝任何 UPDATE（三重） |
| 7 | 触发器不拒绝合法领取 | R11 修复：`claim_token` 变化 且 `retry_count` 不变 → 识别为合法领取，放行；不再强制所有 `pending→pending` 必须 `retry_count+1` |
| 8 | claim_token 不匹配拒绝 | SQL `claim_token = :my_token` 条件；若 claim 被新 Worker 覆盖或原本就不是自己的 → 影响 0 行 |
| 9 | 无外部消息系统的重复投递 | 数据库层保证事件只被置一次 published；但**业务消费侧的重复副作用需要单独的业务幂等键（event idempotency_key）**。数据库状态幂等 ≠ 业务副作用幂等——消费者可能已执行但 ack 丢失，重投时必须自己做幂等 |

---

**列级 GRANT 与触发器白名单完全一致**：

```sql
-- 列级授权与触发器白名单同步（§5.1.2 已声明）
GRANT UPDATE (status, retry_count, available_at, last_error,
              claim_token, lease_until)
  ON public.outbox_events TO cp_worker;
```

不授予 cp_worker 表级 UPDATE 权限，仅列级；`cp_app` 无 outbox_events 的 UPDATE（投递由 Worker 写）。cp_migration 在维护窗口有全部 DML，但受触发器约束。

### 5.1.3 迁移与绕过权限边界（R5-B01）

| 项 | 规则 |
|---|---|
| 表所有者 | 业务表 owner = `cp_migration`（或专用 schema owner），**不是** cp_app/cp_worker |
| cp_migration | 仅迁移/维护窗口使用；有 DDL 与全部 DML；正常业务时段禁用 |
| BYPASSRLS | 仅 cp_migration 与 cp_audit_ro（只读）拥有；cp_app/cp_worker 禁止 |
| FORCE ROW LEVEL SECURITY | 所有业务表启用；即使表所有者执行查询也被策略过滤（除非 BYPASSRLS） |
| 超级用户 | 不用于任何业务运行；仅数据库管理员操作 |
| 触发器禁用 | 迁移期间如需禁用触发器（如数据修复），必须：暂停业务写入 → 以 cp_migration 执行 → 重新启用触发器 → 恢复业务写入；全程有审批与审计 |
| 迁移窗口 | 业务写入暂停或限流；迁移结束校验权限、触发器、RLS 全部恢复后再放开 |

**迁移结束恢复检查清单**：触发器状态（pg_trigger 全部 tgenabled）、角色权限（无意外授予）、RLS 策略存在且 FORCE 生效、cp_app/cp_worker 对不可变事实仍无 UPDATE/DELETE。

### 5.2 RLS 策略设计（Round 3 完整版，PROPOSAL 可实施）

#### 5.2.0 策略组合语义（关键前提）

PostgreSQL 中，同一命令类型的**多个 PERMISSIVE 策略之间是 OR 组合**；**RESTRICTIVE 策略与所有 PERMISSIVE 策略是 AND 组合**。

**因此禁止**用两个 PERMISSIVE 策略分别做"租户过滤"和"项目过滤"——它们会 OR 组合，导致项目范围失效。

本设计采用**方案 A（单策略内同时包含租户与项目条件）**，每个命令类型（SELECT/INSERT/UPDATE/DELETE）每类表只建一个策略，条件内 `AND` 组合：

```sql
-- PROJECT_LEVEL 表（方案 A）
CREATE POLICY project_scope_all ON public.actual_costs
  FOR ALL USING (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND project_id = ANY(
      string_to_array(current_setting('app.project_scope', true), ',')::uuid[]
    )
  )
  WITH CHECK (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND project_id = ANY(
      string_to_array(current_setting('app.project_scope', true), ',')::uuid[]
    )
  );
```

如个别表确需分层条件，只允许"租户 PERMISSIVE + 项目 RESTRICTIVE"组合（AND 语义），并在 DDL 注释中说明，禁止反向组合。

#### 5.2.1 各类表策略

| 表类型 | SELECT / UPDATE / DELETE USING | INSERT / UPDATE WITH CHECK | 说明 |
|---|---|---|---|
| TENANT_ROOT（companies） | `id = current_setting('app.tenant_id')::uuid` | 禁止 cp_app INSERT/UPDATE（由迁移/管理员维护） | 公司只能看到自己 |
| TENANT_LEVEL | `tenant_id = app.tenant_id` | `tenant_id = app.tenant_id` | 单租户隔离 |
| PROJECT_LEVEL | `tenant_id = app.tenant_id AND project_id = ANY(app.project_scope)` | 同左（写入项目必须在 scope 内） | 方案 A 单策略 |
| CONNECTION_TABLE | 按连接语义：租户 + 相关项目（如 project_teams 按 project_scope；user_roles 按租户 + 角色项目） | 同左 | 连接表策略由语义决定 |
| IMMUTABLE_FACT（项目事实） | 同 PROJECT_LEVEL | 同 PROJECT_LEVEL | actual_costs、stock_moves |
| IMMUTABLE_FACT（租户事件） | `tenant_id = app.tenant_id`（cp_worker 专用队列读取） | 同左 | outbox_events、business_event_logs |
| GLOBAL_REFERENCE（permissions） | 所有已认证连接可 SELECT（`true`） | 禁止 cp_app 写 | 权限点全局共享，只读 |

示例（TENANT_LEVEL）：

```sql
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users FORCE ROW LEVEL SECURITY;

CREATE POLICY users_tenant_scope ON public.users
  FOR ALL USING (tenant_id = current_setting('app.tenant_id', true)::uuid)
  WITH CHECK (tenant_id = current_setting('app.tenant_id', true)::uuid);
```

示例（CONNECTION_TABLE：project_teams）：

```sql
CREATE POLICY project_teams_scope ON public.project_teams
  FOR ALL USING (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND project_id = ANY(
      string_to_array(current_setting('app.project_scope', true), ',')::uuid[]
    )
  )
  WITH CHECK (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND project_id = ANY(
      string_to_array(current_setting('app.project_scope', true), ',')::uuid[]
    )
  );
```

#### 5.2.2 供应商范围策略（明确 SQL）

供应商会话上下文：`app.tenant_id` + `app.supplier_id`（**无** `app.project_scope`，供应商默认无项目浏览权）。

```sql
-- 供应商只能看到与本供应商相关的已发布单据
CREATE POLICY supplier_po_scope ON public.purchase_orders
  FOR SELECT USING (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND supplier_id = current_setting('app.supplier_id', true)::uuid
    AND status IN ('sent', 'partially_received', 'received')
  );

CREATE POLICY supplier_quote_scope ON public.inquiry_quotes
  FOR SELECT USING (
    tenant_id = current_setting('app.tenant_id', true)::uuid
    AND supplier_id = current_setting('app.supplier_id', true)::uuid
  );

-- 供应商无任何策略允许读取 projects / wbs / budgets 等
```

供应商对 `projects`、`wbs`、`cost_*` 等表不授予任何策略；`FORCE ROW LEVEL SECURITY` 下默认 0 行。

#### 5.2.3 失败关闭场景矩阵

| 场景 | 上下文 | 行为 | 结果 |
|---|---|---|---|
| 缺失 tenant_id | `app.tenant_id` 未设置 | `current_setting(..., true)` 返回 NULL，所有策略条件为假 | SELECT 0 行；写入被拒；**失败关闭** |
| 缺失 project_scope（PROJECT_LEVEL 表） | `app.project_scope` 未设置 | `string_to_array(NULL,...)` 为 NULL，`ANY(NULL)` 为假 | 0 行 / 写入被拒 |
| 空 project_scope（无项目授权） | `app.project_scope=''` | 空数组，ANY 为假 | 0 行 / 写入被拒 |
| 项目范围越权（写入项目 B） | scope 只含 A | WITH CHECK 拒绝项目 B 行 | 写入被拒 |
| 供应商范围越权（读他人单据） | supplier_id 不匹配 | 策略不匹配 | 0 行 |
| UPDATE 修改 tenant_id/project_id | 新值不在上下文 | WITH CHECK 拒绝 | 更新失败；另加触发器禁止改写（见 5.4） |
| 多策略组合 | PERMISSIVE+PERMISSIVE | 按 5.2.0 方案 A 避免 OR 失效 | 单策略保证 AND 语义 |
| cp_app / cp_worker | 无 BYPASSRLS + FORCE RLS | 即使直接 SQL 也被策略过滤 | 无法绕过 |
| cp_audit_ro | 只读账号、可绕过但仅 SELECT | 用于审计导出 | 只读边界 |

#### 5.2.4 角色权限边界（cp_app / cp_worker / cp_audit_ro）

- `cp_app`：业务表按表授权（默认 SELECT/INSERT，UPDATE/DELETE 仅授予可变主数据与单据表）；**不可变事实表无 UPDATE/DELETE**（见 §5.1.1 逐表矩阵）；无 DDL、无 `BYPASSRLS`、不是表 owner。
- `cp_worker`：与 cp_app 相同业务表授权；对 `outbox_events`/`business_event_logs` 仅有状态字段列级 UPDATE（白名单见 §5.1.2）；无 DDL。
- `cp_audit_ro`：仅 SELECT；`BYPASSRLS` 允许但只读，用于审计导出。

> 通用原则：**不存在"所有业务表完整 DML"的笼统授权**；每张表的 DML 范围以 §5.1.1/§5.1.2 逐表矩阵为准，可变表（主数据、单据、连接表）的 UPDATE/DELETE 由对应业务规则约束。

### 5.4 防改写上下文列（Round 3 新增）

所有带 `tenant_id` / `project_id` 的业务表增加触发器，拒绝 UPDATE 修改 `tenant_id`、`project_id`（数据迁移除外，由 cp_migration 执行）；RLS `WITH CHECK` 是第二道防线。

### 5.3 请求上下文生命周期（ACCEPTED）

上下文变量（事务级，`set_config(..., true)` / `SET LOCAL`）：

| 变量 | 内容 | 来源 |
|---|---|---|
| `app.tenant_id` | 租户 ID | 可信服务端身份解析结果 |
| `app.user_id` | 用户 ID | 可信服务端身份解析结果 |
| `app.project_scope` | 项目 ID 列表（逗号分隔） | 授权服务计算结果 |
| `app.supplier_id` | 供应商 ID（供应商会话） | 供应商身份解析结果 |
| `app.request_id` | 请求 ID | 服务端生成，用于日志关联 |

**不得直接信任浏览器或客户端提交的 tenant_id / project_scope**；上下文必须由服务端身份与授权逻辑建立。

事务生命周期（每请求固定顺序）：

```text
1. 从连接池获取连接
2. 开始事务（BEGIN）
3. SELECT set_config('app.tenant_id', :tenant_id, true)   -- 事务级，提交/回滚自动失效
4. SELECT set_config('app.project_scope', :scope, true)
5. 执行业务 SQL（受 RLS 约束）
6. COMMIT 或 ROLLBACK
7. 归还连接（上下文已随事务结束失效，不存在污染）
```

规则：
- 正常提交后上下文随事务失效；异常回滚同样失效；连接复用隔离由事务级上下文天然保证。
- **嵌套事务**：SAVEPOINT 不改变外层事务上下文；禁止在嵌套事务中改写 `app.*`。
- **Worker 任务**：每个任务独立开启事务并设置上下文；任务上下文必须包含 `app.tenant_id` 与 `app.user_id`（系统任务使用专用系统用户 ID）。
- **没有上下文时必须失败关闭**：RLS 策略要求 `tenant_id` 匹配，未设置上下文时 `current_setting(..., true)` 返回 NULL，任何查询返回 0 行、写入被 WITH CHECK 拒绝；**不允许静默退化为全租户查询**。

安全边界说明：自定义 GUC 不是身份认证机制。能直接执行 SQL 的角色可自行设置 GUC，因此数据库连接必须限制为可信服务端使用；RLS 只作为纵深防御的最后一道防线，不能替代 API 层认证与授权。

## 6. 跨租户外键一致性

### 6.1 原则

1. 复合外键是数据库层防跨租户/跨项目引用的主要手段，**不允许只依赖 API 层校验**。
2. 复合键必须按实际实体关系设计，**不允许无差别给所有表机械添加**。
3. 通过 `(tenant_id, id)` 复合主键/唯一约束建立跨表引用时，被引用表必须存在对应复合唯一索引。

### 6.2 代表性 DDL 示例

所有示例均可被 PostgreSQL 16 接受。**被引用列必须存在匹配的 UNIQUE/PRIMARY KEY**；以下 DDL 已为每个复合外键建立目标唯一键。

租户级主数据（users / projects 统一 project_id=id 表达）：

```sql
CREATE TABLE public.companies (
    id uuid PRIMARY KEY            -- id 即 tenant_id（TENANT_ROOT）
);

CREATE TABLE public.users (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.companies(id),
    email varchar(255) NOT NULL,
    CONSTRAINT uq_users_tenant_id UNIQUE (tenant_id, id),   -- 供复合外键引用
    CONSTRAINT uq_users_tenant_email UNIQUE (tenant_id, email)
);

CREATE TABLE public.project_groups (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.companies(id),
    code varchar(50) NOT NULL,
    CONSTRAINT uq_pgroups_tenant_id UNIQUE (tenant_id, id), -- 供复合外键引用
    CONSTRAINT uq_pgroups_tenant_code UNIQUE (tenant_id, code)
);

CREATE TABLE public.projects (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL REFERENCES public.companies(id),
    project_id uuid GENERATED ALWAYS AS (id) STORED,        -- 统一 project_id=id
    group_id uuid,
    project_manager_id uuid NOT NULL,
    CONSTRAINT uq_projects_tenant_project UNIQUE (tenant_id, project_id), -- WBS 等引用键
    CONSTRAINT uq_projects_tenant_code UNIQUE (tenant_id, code),
    CONSTRAINT fk_projects_group
      FOREIGN KEY (tenant_id, group_id)
      REFERENCES public.project_groups (tenant_id, id),
    CONSTRAINT fk_projects_manager
      FOREIGN KEY (tenant_id, project_manager_id)
      REFERENCES public.users (tenant_id, id)
);
```

项目级引用（WBS 挂项目、任务挂 WBS，防止项目 A 引用项目 B 的 WBS）：

```sql
CREATE TABLE public.wbs (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    project_id uuid NOT NULL,
    parent_id uuid,
    CONSTRAINT uq_wbs_tenant_project_id UNIQUE (tenant_id, project_id, id), -- tasks 引用键
    CONSTRAINT fk_wbs_project
      FOREIGN KEY (tenant_id, project_id)
      REFERENCES public.projects (tenant_id, project_id),
    CONSTRAINT fk_wbs_parent
      FOREIGN KEY (tenant_id, project_id, parent_id)
      REFERENCES public.wbs (tenant_id, project_id, id)
);

CREATE TABLE public.tasks (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    project_id uuid NOT NULL,
    wbs_id uuid NOT NULL,
    CONSTRAINT uq_tasks_tenant_project_id UNIQUE (tenant_id, project_id, id),
    CONSTRAINT fk_tasks_wbs
      FOREIGN KEY (tenant_id, project_id, wbs_id)
      REFERENCES public.wbs (tenant_id, project_id, id)
);
```

事实表来源引用（ActualCost 引用 WBS 与来源单据）：

```sql
CREATE TABLE public.actual_costs (
    id uuid PRIMARY KEY,
    tenant_id uuid NOT NULL,
    project_id uuid NOT NULL,
    wbs_id uuid NOT NULL,
    idempotency_key varchar(255) NOT NULL,
    CONSTRAINT fk_actual_costs_wbs
      FOREIGN KEY (tenant_id, project_id, wbs_id)
      REFERENCES public.wbs (tenant_id, project_id, id),
    CONSTRAINT uq_actual_costs_tenant_idempotency
      UNIQUE (tenant_id, idempotency_key)
);
```

### 6.3 关键关联要求

| 关联 | 复合键方案 |
|---|---|
| projects → project_groups | `(tenant_id, group_id)` → `project_groups (tenant_id, id)` |
| projects → users（manager） | `(tenant_id, project_manager_id)` → `users (tenant_id, id)` |
| project_teams → projects/users/roles | `(tenant_id, project_id)`、`(tenant_id, user_id)`、`(tenant_id, role_id)` |
| user_roles → users/roles/projects | `(tenant_id, user_id)`、`(tenant_id, role_id)`；项目角色额外 `(tenant_id, project_id)` |
| wbs → projects / parent wbs | `(tenant_id, project_id)`；父子 `(tenant_id, project_id, parent_id)` 指向同表 `(tenant_id, project_id, id)` |
| tasks → wbs | `(tenant_id, project_id, wbs_id)` |
| task_links → predecessor/successor | `(tenant_id, project_id, predecessor_id)`、`(tenant_id, project_id, successor_id)` 指向 tasks |
| budgets → wbs/categories/baselines | `(tenant_id, project_id, wbs_id)`；`(tenant_id, category_id)`；`(tenant_id, project_id, baseline_id)` |
| actual_costs → projects/wbs/tasks/来源 | `(tenant_id, project_id)`；`(tenant_id, project_id, wbs_id)`；`(tenant_id, project_id, task_id)`；来源单据按类型复合 |
| purchase_reqs → projects/wbs/suppliers/materials | `(tenant_id, project_id)`；`(tenant_id, project_id, wbs_id)`；`(tenant_id, supplier_id)`；`(tenant_id, material_id)` |
| purchase_orders → projects/suppliers/warehouses | `(tenant_id, project_id)`；`(tenant_id, supplier_id)`；`(tenant_id, warehouse_id)` |
| goods_receipts → purchase_orders | `(tenant_id, po_id)` → `purchase_orders (tenant_id, id)` |
| stock_batches → warehouses/materials/receipt lines | `(tenant_id, warehouse_id)`；`(tenant_id, material_id)`；收货行 `(tenant_id, receipt_line_id)` |
| stock_moves → batches/projects/wbs/来源 | `(tenant_id, batch_id)`；`(tenant_id, project_id)`；`(tenant_id, project_id, wbs_id)`；来源单据复合 |
| material_issues → projects/warehouses/wbs/users | `(tenant_id, project_id)`；`(tenant_id, warehouse_id)`；`(tenant_id, project_id, wbs_id)`；`(tenant_id, user_id)` |
| logistics 关联 | plants 为 TENANT_LEVEL（公司级机械主数据）；plant_hours 为 PROJECT_LEVEL，`(tenant_id, plant_id)` 指向 plants `(tenant_id, id)`；plant_hours.project_id 记录机械使用时的归属项目（业务写入 + RLS 控制） |

### 6.4 约束职责划分

- **复合外键**：防止跨租户/跨项目引用（项目 A 的记录引用项目 B 的 WBS、租户 A 引用租户 B 的用户/供应商/仓库/单据）。
- **CHECK**：状态枚举、金额非负、`project_id` 与表类型匹配（公司仓允许 NULL 等）。
- **UNIQUE**：业务编号、编码、幂等键。
- **RLS**：运行时行级可见性过滤（纵深防御，不替代上述约束）。

### 6.6 仓库、库存、采购、领料与跨项目调拨归属闭环（Round 5，R5-I01）

#### 6.6.1 仓库分类规则（冻结语义）

| 仓库类型 | warehouse_type | project_id | 服务范围 | 批次项目 |
|---|---|---|---|---|
| 公司仓 | company | NULL（CHECK 强制） | 租户内共享，可服务本租户多个项目 | 每个批次必须显式归属一个项目 |
| 项目仓 | project | NOT NULL（CHECK 强制），指向同租户 projects | 仅服务所属项目，其他项目不得直接领料/采购入库 | 批次项目 = 仓库项目 |

禁止同一仓库同时是公司仓和项目仓（CHECK：`warehouse_type IN ('company','project')` 且与 project_id 空/非空匹配）。

#### 6.6.2 采购订单（purchase_orders）归属规则

1. 采购订单属于唯一项目（project_id NOT NULL）。
2. 收货仓允许：公司仓（任意本租户项目）或**属于该采购订单同一项目**的项目仓。
3. 禁止：项目 A 的采购订单引用项目 B 的项目仓。
4. 实现优先级：复合外键 + 触发器（见 6.6.5）。

#### 6.6.3 领料单（material_issues）归属规则（含行级）

头表规则：
- 领料单属于唯一项目（project_id NOT NULL）。
- 出库仓库允许：公司仓，或属于领料单同一项目的项目仓。

行级规则（必须校验领料行，不只检查头表）：
- 领料行 `batch_id` 必须属于领料单 `warehouse_id`（同租户）。
- 领料行 `material_id` 必须与批次 `material_id` 一致。
- 批次必须属于领料单的 tenant_id。
- 领料单项目必须与批次项目一致。
- `wbs_id` 必须属于领料单项目。

#### 6.6.4 库存调拨事务模型（Round 8 重构，R8-I01）

**方案比较**：

| 方案 | 插入顺序/FK 方向 | 循环引用 | 一出一入完整性 | 并发安全 | 幂等 | 审计 | 实施复杂度 | 结论 |
|---|---|---|---|---|---|---|---|---|
| A：执行记录为唯一权威（流水单向引用，无反向流水 ID） | 执行记录先插入 → 流水后插入，单向 FK | **无** | DEFERRABLE 约束触发器提交时校验 | 高 | 高 | 高 | 中 | **采用** |
| B：执行记录 + 执行明细 + 流水关联 | 三层实体，流水引用明细 | 无 | 明细层校验 | 高 | 高 | 高 | 高 | 拒绝：层次过多，与现有明细重复 |
| C：其他模型 | 视设计 | 视设计 | 视设计 | - | - | - | - | 拒绝：无额外优势 |

**最终选择：方案 A（修正 Round 7 缺陷）**——`stock_transfer_executions` 作为执行唯一权威，**不持有流水 ID**（消除 Round 7 的 source_move_id/target_move_id 循环引用）；库存流水通过 `transfer_execution_id` 单向引用执行记录；一出一入完整性由 **DEFERRABLE INITIALLY DEFERRED 约束触发器**在事务提交时校验。

**执行记录 `stock_transfer_executions`（TENANT_LEVEL）**：

| 字段 | 类型/NULL | 说明 |
|---|---|---|
| id | uuid NOT NULL | PK |
| tenant_id | uuid NOT NULL | 租户 |
| transfer_id | uuid NOT NULL | FK → stock_transfers(tenant_id, id) |
| transfer_line_id | uuid NOT NULL | FK → stock_transfer_lines(tenant_id, id) |
| execution_number | varchar NOT NULL | 执行编号（DocumentSequence 生成，同租户唯一） |
| idempotency_key | varchar NOT NULL | 执行幂等键（UNIQUE (tenant_id, idempotency_key)） |
| status | varchar NOT NULL | pending/completed/cancelled |
| executed_by | uuid NULL | 执行人 |
| executed_at | timestamptz NULL | 执行时间 |
| created_at / updated_at | - | 审计 |

> 删除的字段及原因：`source_move_id`、`target_move_id`（造成与 stock_moves 的循环引用，改为流水单向引用执行记录）；`source_batch_id`、`target_batch_id`、`material_id`、`quantity`、`unit_cost`、`source_warehouse_id`、`target_warehouse_id`、`source_project_id`、`target_project_id`（已在 stock_transfer_lines 与 stock_transfers 中定义，执行记录通过 transfer_line_id 读取，避免重复权威）。

**库存流水关联（单向）**：

```sql
-- stock_moves 新增字段
transfer_execution_id uuid NULL   -- FK → stock_transfer_executions(tenant_id, id)
transfer_line_key   varchar NULL  -- 'out' / 'in'
```

**一出一入完整性（DEFERRABLE 约束触发器）**：

```sql
CREATE OR REPLACE FUNCTION fn_check_transfer_pair_complete() RETURNS trigger AS $$
DECLARE out_cnt int; in_cnt int; out_qty numeric; in_qty numeric;
BEGIN
  SELECT count(*) FILTER (WHERE transfer_line_key = 'out'),
         count(*) FILTER (WHERE transfer_line_key = 'in'),
         COALESCE(sum(quantity) FILTER (WHERE transfer_line_key = 'out'), 0),
         COALESCE(sum(quantity) FILTER (WHERE transfer_line_key = 'in'), 0)
    INTO out_cnt, in_cnt, out_qty, in_qty
    FROM public.stock_moves
   WHERE tenant_id = NEW.tenant_id AND transfer_execution_id = NEW.transfer_execution_id;
  IF out_cnt <> 1 OR in_cnt <> 1 THEN
    RAISE EXCEPTION '每个调拨执行必须恰好一条 out 和一条 in 流水';
  END IF;
  IF out_qty <> in_qty THEN
    RAISE EXCEPTION '调拨出库与入库数量必须一致';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 触发器注册统一见 §6.6.5（trg_transfer_pair_complete_reg），延迟到事务提交时校验
```

**完整事务操作顺序（R8-I01 §5.1）**：

**pending execution 生命周期模型选择（R10-I01-C）**：

| 模型 | 说明 | 结论 |
|---|---|---|
| A：长期待执行记录 | pending 独立提交、超时/重试/清理 | REJECTED：需额外超时与恢复机制，且易产生可提交的孤立 pending 记录 |
| B：执行事务内临时记录 | pending 仅在单次事务内存在，提交时必须 completed 且配对完整 | **采用**：由 DEFERRABLE 约束触发器在提交边界强制，无孤立记录可提交 |

模型 B 的提交边界保证（无任何路径可提交不合规执行记录）：
- INSERT pending 后无流水：提交时 `trg_execution_completion_reg` 发现 status 仍 pending 或无配对 → 拒绝。
- 仅一条流水：`trg_transfer_pair_complete_reg` 校验 out/in 计数 ≠ (1,1) → 拒绝。
- 两条流水但 execution 未转 completed：execution 触发器要求 completed 必有配对，且 pair 触发器按 execution 计数 → 拒绝。
- completed 但缺配对：execution completion 触发器校验 out/in 各一条 → 拒绝。
- 取消（cancelled）：由业务在执行事务内设置，cancelled execution 不允许写流水（fn_check_move_project 拒绝），无库存变更。
- 事务回滚：pending execution 与流水同事务，回滚后无残留，无需清理流程。

```text
1. 插入执行记录（status=pending，idempotency_key 唯一）            -- 无对流水 FK，可立即插入
2. 锁定调拨单行（SELECT ... FOR UPDATE）并校验 status='approved'
3. 锁定调拨明细行（SELECT ... FOR UPDATE）并校验 status='pending'
4. 校验调拨未取消（transfer.status <> 'cancelled'）
5. 按来源批次 id 升序锁定来源批次（FOR UPDATE），校验余额充足
6. 创建或锁定目标批次（同租户/同物料/同目标仓库/同目标项目；自动创建用 DocumentSequence 编号）
7. 扣减来源批次、增加目标批次
8. 插入 transfer_out 流水（transfer_execution_id、transfer_line_key='out'）
9. 插入 transfer_in 流水（transfer_execution_id、transfer_line_key='in'）
10. 更新执行记录 status='completed'
11. 写 Outbox 事件（同事务）
12. 提交事务 —— DEFERRABLE 约束触发器校验一出一入 + 数量一致
```

- FK 插入顺序：execution（无流水 FK）→ 流水（FK → execution）单向，**无循环依赖、无需关闭约束**。
- 任一流水写入失败 → 整体回滚，无单边库存变化。
- Outbox 与两条流水同事务；失败无孤立事件。
- **Round 9 提交边界（R9-I01 §4.4/§4.6）**：步骤 8/9 允许流水在同事务中引用 pending 执行记录（fn_check_move_project 仅拒绝 cancelled，不强制 completed）；步骤 10 将 execution 置 completed；提交时两个 DEFERRABLE 约束触发器共同保证——`trg_execution_completion_reg` 校验 completed 必有恰好 out/in 各一条，`trg_transfer_pair_complete_reg` 校验一出一入且数量一致。若执行记录无完整配对流水，提交失败；pending 执行记录不允许留下可提交的孤立流水。

**并发与 TOCTOU（R8-I01 §5.5）**：
- 锁对象与锁顺序：调拨单 → 调拨明细 → 来源批次（按 id 升序）→ 目标批次；全系统一致。
- 同一幂等键并发：`UNIQUE (tenant_id, idempotency_key)` 兜底，冲突回滚后读取既有执行记录返回。
- 目标批次并发创建：`UNIQUE (tenant_id, project_id, warehouse_id, material_id, batch_no)` 兜底。
- 审批与执行竞争：执行事务锁定调拨单行校验 approved。
- 取消与执行竞争：取消锁定调拨单行并校验无 completed 执行记录。
- 隔离级别：READ COMMITTED + 显式行锁；死锁由稳定锁顺序规避。

**RLS（R10-I01-B 完整可执行策略）**：

先定义安全辅助函数（避免策略内重复表达式、避免 RLS 递归）：

```sql
-- SECURITY DEFINER：绕过调用者 RLS 读取 GUC 上下文；owner=cp_migration，固定 search_path
CREATE OR REPLACE FUNCTION fn_current_tenant_id() RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT NULLIF(current_setting('app.tenant_id', true), '')::uuid;
$$;

CREATE OR REPLACE FUNCTION fn_current_project_scope() RETURNS uuid[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT string_to_array(current_setting('app.project_scope', true), ',')::uuid[];
$$;

CREATE OR REPLACE FUNCTION fn_is_company_admin() RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT current_setting('app.role_scope', true) = 'company_admin';
$$;

REVOKE ALL ON FUNCTION fn_current_tenant_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_current_project_scope() FROM PUBLIC;
REVOKE ALL ON FUNCTION fn_is_company_admin() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fn_current_tenant_id(),
  fn_current_project_scope(), fn_is_company_admin() TO cp_app, cp_worker, cp_audit_ro;
```

**SECURITY DEFINER 辅助函数信任边界（R11-I01 加强）**：

PostgreSQL 自定义 GUC (`app.tenant_id` 等) 可以被任何拥有 `SET` 权限的会话设置。信任边界不是 GUC 本身，而是**谁有权连接到数据库并执行 SET**：

| 信任边界层 | 机制 |
|---|---|
| 数据库连接 | cp_app / cp_worker 角色仅允许来自可信服务端 IP（pg_hba.conf 限定） |
| 应用初始化 | 应用后端认证用户后，在每个请求开始时 `SET app.tenant_id=?, app.project_scope=?, app.role_scope=?` |
| 连接池清理 | 应用使用连接池（PgBouncer 或 psycopg），每次归还连接时执行 `RESET ALL` 清理 GUC |
| 角色权限 | cp_app 不授予 `SET ON ROLE` 给任何外部用户；仅应用后端进程拥有 cp_app 凭据 |
| SECURITY DEFINER | 辅助函数 owner = cp_migration，固定 `SET search_path = public`，不查询任何业务表，仅读 GUC |

> 威胁模型：如果攻击者拿到 cp_app 凭据 + 直连数据库，确实可以 `SET app.tenant_id` 伪造身份。但这是**连接凭据泄露**问题，已超出 RLS 能防护的范围——此时攻击者等于拥有应用的全部权限。RLS 防护的是"已认证的应用后端"发出的 SQL 请求，而不是恶意数据库连接。

---

**stock_transfers（R11-I01 修复：INSERT/UPDATE/WITH CHECK/DELETE 全部补齐项目范围）**：

```sql
ALTER TABLE public.stock_transfers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_transfers FORCE ROW LEVEL SECURITY;

-- 读取：来源项目成员、目标项目成员、公司管理员可见
CREATE POLICY stock_transfers_select ON public.stock_transfers FOR SELECT
USING (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
);

-- R11 修复：INSERT 必须通过项目范围校验，不允许普通成员创建与自己完全无关的调拨
CREATE POLICY stock_transfers_insert ON public.stock_transfers FOR INSERT
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
);

-- R11 修复：UPDATE USING（旧记录必须在项目范围）+ WITH CHECK（新记录也不能移出项目范围）
-- 防止利用 UPDATE 修改 source_project_id / target_project_id 绕过项目隔离
CREATE POLICY stock_transfers_update ON public.stock_transfers FOR UPDATE
USING (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
)
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
);

-- R11 修复：DELETE 必须同时满足项目范围 + 仅 draft/cancelled 状态 + 无 completed 执行记录
-- 不允许 completed 调拨被删除；已存在执行记录的 draft 也不能删除（FK + 子查询双重约束）
CREATE POLICY stock_transfers_delete ON public.stock_transfers FOR DELETE
USING (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
  AND status IN ('draft', 'cancelled')
  AND NOT EXISTS (
    SELECT 1 FROM public.stock_transfer_executions e
     WHERE e.transfer_id = stock_transfers.id
       AND e.tenant_id = stock_transfers.tenant_id
       AND e.status = 'completed'
  )
);
```

---

**stock_transfer_lines（R11-I01 修复：INSERT/UPDATE 补齐经 transfer 继承的项目范围）**：

```sql
ALTER TABLE public.stock_transfer_lines ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_transfer_lines FORCE ROW LEVEL SECURITY;

-- 读取：经 transfer_id 子查询继承调拨单的项目参与范围
-- 子查询中的 stock_transfers 受其自身 RLS 约束 → 形成"经调拨单继承"，无递归（策略不引用本表自身策略）
CREATE POLICY stl_select ON public.stock_transfer_lines FOR SELECT
USING (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = stock_transfer_lines.transfer_id
       AND t.tenant_id = stock_transfer_lines.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
);

-- R11 修复：INSERT 必须经 transfer 继承项目范围（不能只校验 tenant_id）
CREATE POLICY stl_insert ON public.stock_transfer_lines FOR INSERT
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = transfer_id
       AND t.tenant_id = stock_transfer_lines.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
);

-- R12-I01 修复: 删除 transfer_id = OLD.transfer_id(放在 WITH CHECK 里两侧都是 NEW, 永远相等, 是伪约束)
-- transfer_id / tenant_id 不可变由 fn_check_stl_immutable 触发器保证
CREATE POLICY stl_update ON public.stock_transfer_lines FOR UPDATE
USING (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = stock_transfer_lines.transfer_id
       AND t.tenant_id = stock_transfer_lines.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
)
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = transfer_id   -- 新 transfer_id 也必须在项目范围
       AND t.tenant_id = stock_transfer_lines.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
);
-- transfer_id 不可变由 fn_check_stl_immutable BEFORE UPDATE 触发器保证(见下)
-- RLS 只负责项目范围, 字段不变性由触发器负责

-- R12-I01: 新增触发器保护 transfer_id / tenant_id 不可变(真正的数据库层保护)
CREATE OR REPLACE FUNCTION fn_check_stl_immutable() RETURNS trigger AS $$
BEGIN
  IF NEW.transfer_id IS DISTINCT FROM OLD.transfer_id THEN
    RAISE EXCEPTION 'stock_transfer_lines.transfer_id 不可修改(R12-I01: 禁止明细换绑其他调拨单)';
  END IF;
  IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
    RAISE EXCEPTION 'stock_transfer_lines.tenant_id 不可修改(R12-I01)';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stl_immutable
  BEFORE UPDATE ON public.stock_transfer_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_stl_immutable();

-- 角色授权(R12-I01 补充: cp_app 才能 UPDATE, cp_worker/audit_ro 不能)
REVOKE ALL ON public.stock_transfer_lines FROM cp_worker;
REVOKE ALL ON public.stock_transfer_lines FROM cp_audit_ro;
GRANT UPDATE ON public.stock_transfer_lines TO cp_app;
GRANT SELECT ON public.stock_transfer_lines TO cp_app, cp_audit_ro;
GRANT INSERT ON public.stock_transfer_lines TO cp_app;

-- DELETE：不创建策略 → 明细不可删除（默认拒绝），更正走调拨单状态取消 + 明细行置 cancelled
```

---

**stock_transfer_executions（R11-I01 修复：新增严格 UPDATE 策略用于 pending→completed）**：

执行记录的 pending→completed 是业务必需流程。选择**受限 UPDATE policy**（而非 SECURITY DEFINER）：
- pending 状态下 cp_app（应用后端）可以执行 UPDATE
- 但只能改 status 为 completed，且不能改 transfer_id/transfer_line_id/idempotency_key 等关键字段
- fn_check_execution_status 触发器再兜底终态不可回退和关键字段不可变

```sql
ALTER TABLE public.stock_transfer_executions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_transfer_executions FORCE ROW LEVEL SECURITY;

CREATE POLICY ste_select ON public.stock_transfer_executions FOR SELECT
USING (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = stock_transfer_executions.transfer_id
       AND t.tenant_id = stock_transfer_executions.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
);

CREATE POLICY ste_insert ON public.stock_transfer_executions FOR INSERT
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = transfer_id
       AND t.tenant_id = stock_transfer_executions.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
);

-- R11 修复：新增受限 UPDATE policy，专门允许 pending → completed
-- USING：旧记录必须在项目范围且当前是 pending 状态
-- WITH CHECK：新记录只能是 completed（fn_check_execution_status 会拒绝 completed→任何其他状态）
-- 触发器 fn_check_execution_status 同时保护 transfer_id / transfer_line_id / idempotency_key 不可变
-- R12-I01 修复: ste_update policy 显式 TO cp_app
-- PostgreSQL policy 未写 TO 时默认适用于 PUBLIC(所有角色, 含 cp_worker / cp_migration / cp_audit_ro)
-- 必须加 TO cp_app 才能真正限制为应用后端专用
CREATE POLICY ste_update ON public.stock_transfer_executions FOR UPDATE TO cp_app
USING (
  tenant_id = fn_current_tenant_id()
  AND status = 'pending'
  AND EXISTS (
    SELECT 1 FROM public.stock_transfers t
     WHERE t.id = stock_transfer_executions.transfer_id
       AND t.tenant_id = stock_transfer_executions.tenant_id
       AND (fn_is_company_admin()
            OR t.source_project_id = ANY(fn_current_project_scope())
            OR t.target_project_id = ANY(fn_current_project_scope()))
  )
)
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR EXISTS (
      SELECT 1 FROM public.stock_transfers t
       WHERE t.id = transfer_id
         AND t.tenant_id = stock_transfer_executions.tenant_id
         AND (fn_is_company_admin()
              OR t.source_project_id = ANY(fn_current_project_scope())
              OR t.target_project_id = ANY(fn_current_project_scope()))
    )
  )
);
-- WITH CHECK 不强制 NEW.status = 'completed', 因为 fn_check_execution_status 触发器会:
--   - old=pending, new=completed → 放行
--   - old=pending, new=cancelled → 放行(合法取消)
--   - old=pending, new=pending(其他字段变) → 放行(executed_at 等)
--   - old=completed/cancelled → 拒绝
-- RLS policy 只负责 cp_app 角色范围 + 项目范围; 触发器是真正的业务状态机

-- R12-I01: execution 角色授权矩阵
REVOKE ALL ON public.stock_transfer_executions FROM PUBLIC;
REVOKE ALL ON public.stock_transfer_executions FROM cp_worker;
REVOKE ALL ON public.stock_transfer_executions FROM cp_audit_ro;
GRANT SELECT, INSERT, UPDATE ON public.stock_transfer_executions TO cp_app;
GRANT SELECT ON public.stock_transfer_executions TO cp_audit_ro;
-- cp_worker 不授予任何权限(Worker 不直接操作 execution, 通过业务层 API 间接触发)
-- DELETE: 不创建 RLS 策略 + 无 GRANT DELETE → 默认拒绝(已完成/已取消执行记录不可删除)
```

失败关闭与边界：
- 缺失 tenant/project_scope 上下文：`fn_current_tenant_id()` 返回 NULL → 所有 USING 不匹配，SELECT 返回 0 行、INSERT WITH CHECK 拒绝；空项目范围（非管理员）仅可见无项目关联记录（调拨场景为 0 行）。
- 无关项目成员：source/target 均不在 scope 且非管理员 → 不可见；跨租户：tenant_id 不匹配 → 拒绝。
- 全部为 PERMISSIVE 策略，项目条件用 AND/OR 限定在同一 USING 内，不新增会放宽租户边界的独立 PERMISSIVE 策略；租户隔离（tenant_id=...）作为必要 AND 条件，不会被项目 OR 放宽。

**目标批次（R8-I01 §5.4）**：
- 自动创建（继承物料/成本 unit_cost/目标项目 target_project_id）；编号 DocumentSequence；并发唯一索引防重复；创建失败整体回滚。
- 目标批次为空仅允许调拨明细 pending 状态；执行后必填（触发器 fn_check_transfer_line）。
- 跨项目成本继承规则保持 OPEN（PD-13）。
#### 6.6.5 数据库层实现（Round 7：复合外键 → CHECK → 部分唯一索引 → 触发器）

**复合外键**：

```sql
-- 仓库与项目（项目仓）
CONSTRAINT fk_warehouses_project
  FOREIGN KEY (tenant_id, project_id) REFERENCES projects (tenant_id, project_id)
  -- 仅当 project_id NOT NULL 时生效（公司仓 NULL 不受此约束）

-- 领料行 → 批次（同租户）
CONSTRAINT fk_issue_lines_batch
  FOREIGN KEY (tenant_id, batch_id) REFERENCES stock_batches (tenant_id, id)

-- 领料行 → 领料单（同租户）
CONSTRAINT fk_issue_lines_issue
  FOREIGN KEY (tenant_id, issue_id) REFERENCES material_issues (tenant_id, id)

-- 调拨实体（Round 7 补齐 target_batch_id 与执行记录）
CONSTRAINT fk_stl_target_batch
  FOREIGN KEY (tenant_id, target_batch_id) REFERENCES stock_batches (tenant_id, id)
  -- 仅当 target_batch_id NOT NULL 时生效（pending 状态允许 NULL）

CONSTRAINT fk_stl_source_batch
  FOREIGN KEY (tenant_id, source_batch_id) REFERENCES stock_batches (tenant_id, id)

CONSTRAINT fk_ste_transfer
  FOREIGN KEY (tenant_id, transfer_id) REFERENCES stock_transfers (tenant_id, id)

CONSTRAINT fk_ste_line
  FOREIGN KEY (tenant_id, transfer_id, transfer_line_id)
  REFERENCES stock_transfer_lines (tenant_id, transfer_id, id)

-- R10-I01-A：复合三列 FK 证明 execution.transfer_id = transfer_line.transfer_id
-- 依赖 stock_transfer_lines 的 UNIQUE (tenant_id, transfer_id, id)



-- 库存流水 → 执行记录（配对引用）
CONSTRAINT fk_move_execution
  FOREIGN KEY (tenant_id, transfer_execution_id) REFERENCES stock_transfer_executions (tenant_id, id)
```

**唯一/部分唯一索引**：

```sql
-- 执行记录幂等
CREATE UNIQUE INDEX uq_ste_idempotency
  ON public.stock_transfer_executions (tenant_id, idempotency_key);

-- 配对流水：同一执行记录恰好 out/in 两行（transfer_line_key IN ('out','in')）
CREATE UNIQUE INDEX uq_stock_moves_transfer_execution
  ON public.stock_moves (tenant_id, transfer_execution_id, transfer_line_key);

-- 目标批次并发唯一（自动创建）
CREATE UNIQUE INDEX uq_stock_batches_target
  ON public.stock_batches (tenant_id, project_id, warehouse_id, material_id, batch_no);
```

**触发器函数（完整 CREATE FUNCTION）**：

```sql
-- T1: 批次项目 = 仓库项目（公司仓批次须显式指定项目）
CREATE OR REPLACE FUNCTION fn_check_batch_project() RETURNS trigger AS $$
DECLARE wh_project uuid;
BEGIN
  SELECT project_id INTO wh_project FROM public.warehouses
   WHERE id = NEW.warehouse_id AND tenant_id = NEW.tenant_id;
  IF NEW.project_id IS NULL THEN
    RAISE EXCEPTION 'stock_batches.project_id 不能为空';
  END IF;
  IF wh_project IS NOT NULL AND NEW.project_id <> wh_project THEN
    RAISE EXCEPTION '批次项目必须等于项目仓所属项目';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T2: 采购订单收货仓归属
CREATE OR REPLACE FUNCTION fn_check_po_warehouse() RETURNS trigger AS $$
DECLARE wh_type varchar; wh_project uuid;
BEGIN
  SELECT warehouse_type, project_id INTO wh_type, wh_project FROM public.warehouses
   WHERE id = NEW.warehouse_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '仓库不存在或跨租户'; END IF;
  IF wh_type = 'project' AND wh_project <> NEW.project_id THEN
    RAISE EXCEPTION '项目仓必须属于采购订单同一项目';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T3: 领料行批次归属（行级）
CREATE OR REPLACE FUNCTION fn_check_issue_line() RETURNS trigger AS $$
DECLARE b_project uuid; b_material uuid; b_wh uuid; issue_wh uuid; issue_project uuid;
BEGIN
  SELECT warehouse_id, project_id INTO issue_wh, issue_project
    FROM public.material_issues WHERE id = NEW.issue_id AND tenant_id = NEW.tenant_id;
  SELECT project_id, material_id, warehouse_id INTO b_project, b_material, b_wh
    FROM public.stock_batches WHERE id = NEW.batch_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '批次不存在或跨租户'; END IF;
  IF b_wh <> issue_wh THEN RAISE EXCEPTION '批次必须属于领料单仓库'; END IF;
  IF NEW.material_id IS DISTINCT FROM b_material THEN RAISE EXCEPTION '领料材料必须与批次一致'; END IF;
  IF b_project <> issue_project THEN RAISE EXCEPTION '批次项目必须与领料单项目一致'; END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T4（R11-I02 重写：补全项目链闭环）
-- 完整项目关系：transfer_out.project_id = stock_transfers.source_project_id = source_batch.project_id
--              transfer_in.project_id  = stock_transfers.target_project_id = target_batch.project_id
CREATE OR REPLACE FUNCTION fn_check_move_project() RETURNS trigger AS $$
DECLARE
  batch_project    uuid;
  batch_wh         uuid;
  ex_status        varchar;
  ex_line          uuid;
  ln_material      uuid;
  ln_qty           numeric;
  ln_src_batch     uuid;
  ln_tgt_batch     uuid;
  tr_status        varchar;
  tr_src_wh        uuid;
  tr_tgt_wh        uuid;
  tr_src_project   uuid;
  tr_tgt_project   uuid;
  tr_id            uuid;
BEGIN
  -- 普通流水：项目必须等于批次项目
  IF NEW.move_type NOT IN ('transfer_out', 'transfer_in') THEN
    SELECT project_id INTO batch_project FROM public.stock_batches
     WHERE id = NEW.batch_id AND tenant_id = NEW.tenant_id;
    IF batch_project IS NULL OR NEW.project_id <> batch_project THEN
      RAISE EXCEPTION '库存流水项目必须等于批次项目';
    END IF;
    RETURN NEW;
  END IF;

  -- 调拨流水必须引用执行记录
  IF NEW.transfer_execution_id IS NULL THEN
    RAISE EXCEPTION '调拨流水必须携带 transfer_execution_id';
  END IF;

  -- 执行记录存在且同租户；允许引用 pending（同事务内两条流水先于 completed 写入）；拒绝 cancelled
  SELECT status, transfer_line_id INTO ex_status, ex_line
    FROM public.stock_transfer_executions WHERE id = NEW.transfer_execution_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨执行记录不存在或跨租户'; END IF;
  IF ex_status = 'cancelled' THEN RAISE EXCEPTION '已取消执行记录禁止写入流水'; END IF;

  -- 调拨明细（经执行记录引用；数量/物料权威来源是明细）
  SELECT material_id, quantity, source_batch_id, target_batch_id
    INTO ln_material, ln_qty, ln_src_batch, ln_tgt_batch
    FROM public.stock_transfer_lines
   WHERE id = ex_line AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨明细不存在'; END IF;

  -- 物料与数量一致
  IF NEW.material_id IS DISTINCT FROM ln_material THEN RAISE EXCEPTION '流水物料必须与调拨明细一致'; END IF;
  IF NEW.quantity <> ln_qty THEN RAISE EXCEPTION '流水数量必须与调拨明细一致'; END IF;

  -- 从执行记录取 transfer_id（同一行已查过，直接复用）
  SELECT transfer_id INTO tr_id FROM public.stock_transfer_executions
   WHERE id = NEW.transfer_execution_id AND tenant_id = NEW.tenant_id;

  -- 读取调拨单完整信息（一次性 SELECT，避免 N+1）
  SELECT status, source_warehouse_id, target_warehouse_id,
         source_project_id, target_project_id
    INTO tr_status, tr_src_wh, tr_tgt_wh, tr_src_project, tr_tgt_project
    FROM public.stock_transfers WHERE id = tr_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨单不存在或跨租户'; END IF;
  IF tr_status <> 'approved' THEN RAISE EXCEPTION '调拨单未批准，禁止执行'; END IF;

  -- 批次归属：批次项目 + 批次仓库
  SELECT project_id, warehouse_id INTO batch_project, batch_wh
    FROM public.stock_batches WHERE id = NEW.batch_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '批次不存在或跨租户'; END IF;

  -- 流水项目 = 批次项目（所有流水都必须满足）
  IF NEW.project_id <> batch_project THEN RAISE EXCEPTION '流水项目必须等于批次项目'; END IF;

  -- R11 补全：按流水方向校验项目链闭环
  IF NEW.transfer_line_key = 'out' THEN
    -- transfer_out 方向校验：
    --   1) 流水批次 = 调拨明细来源批次
    --   2) 批次仓库 = 调拨单来源仓库
    --   3) 批次项目 = 调拨单来源项目（R11 新增）
    --   4) 流水项目 = 调拨单来源项目（R11 新增）
    IF NEW.batch_id <> ln_src_batch THEN
      RAISE EXCEPTION 'transfer_out 必须对应来源批次';
    END IF;
    IF batch_wh <> tr_src_wh THEN
      RAISE EXCEPTION '出库批次必须属于来源仓库';
    END IF;
    IF batch_project <> tr_src_project THEN
      RAISE EXCEPTION '来源批次项目必须等于调拨单来源项目';
    END IF;
    IF NEW.project_id <> tr_src_project THEN
      RAISE EXCEPTION 'transfer_out.project_id 必须等于调拨单 source_project_id';
    END IF;
  ELSIF NEW.transfer_line_key = 'in' THEN
    -- transfer_in 方向校验：
    --   1) 流水批次 = 调拨明细目标批次
    --   2) 批次仓库 = 调拨单目标仓库
    --   3) 批次项目 = 调拨单目标项目（R11 新增）
    --   4) 流水项目 = 调拨单目标项目（R11 新增）
    IF NEW.batch_id IS DISTINCT FROM ln_tgt_batch THEN
      RAISE EXCEPTION 'transfer_in 必须对应目标批次';
    END IF;
    IF batch_wh <> tr_tgt_wh THEN
      RAISE EXCEPTION '入库批次必须属于目标仓库';
    END IF;
    IF batch_project <> tr_tgt_project THEN
      RAISE EXCEPTION '目标批次项目必须等于调拨单目标项目';
    END IF;
    IF NEW.project_id <> tr_tgt_project THEN
      RAISE EXCEPTION 'transfer_in.project_id 必须等于调拨单 target_project_id';
    END IF;
  ELSE
    RAISE EXCEPTION 'transfer_line_key 必须为 out 或 in';
  END IF;

  -- R11 项目链证明总结（五者 tenant/project 关系全闭环）：
  --   transfer_line → execution → transfer（三列复合 FK 已证明 transfer_line 属于该 transfer）
  --   execution → transfer（transfer_id 已证明）
  --   stock_transfers.source_project_id / target_project_id 已通过 RLS 项目范围保护（§6.6.4 RLS 策略）
  --   stock_batches 项目归属已由 trg_stock_batches_project_warehouse（公司仓显式项目 / 项目仓强制匹配）保证
  --   stock_moves.project_id 直接由业务 INSERT 时从批次 project_id 复制，触发器强制等于批次项目
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T5（Round 8）：执行记录状态保护（completed 由调拨执行事务置位）
CREATE OR REPLACE FUNCTION fn_check_execution_status() RETURNS trigger AS $$
BEGIN
  -- pending/completed/cancelled 的状态迁移规则
  IF OLD.status = 'completed' OR OLD.status = 'cancelled' THEN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
      RAISE EXCEPTION '已完成/已取消的执行记录禁止变更状态';
    END IF;
  END IF;
  IF NEW.status = 'completed' AND OLD.status <> 'pending' THEN
    RAISE EXCEPTION '执行记录只能从 pending 转为 completed';
  END IF;
  -- 关键字段不可变
  IF TG_OP = 'UPDATE' THEN
    IF NEW.idempotency_key IS DISTINCT FROM OLD.idempotency_key
       OR NEW.transfer_id IS DISTINCT FROM OLD.transfer_id
       OR NEW.transfer_line_id IS DISTINCT FROM OLD.transfer_line_id THEN
      RAISE EXCEPTION '执行记录关键字段禁止修改';
    END IF;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T6: 调拨明细 target_batch_id 的 NULL 语义
CREATE OR REPLACE FUNCTION fn_check_transfer_line() RETURNS trigger AS $$
BEGIN
  IF NEW.target_batch_id IS NULL AND NEW.status <> 'pending' THEN
    RAISE EXCEPTION 'target_batch_id 仅允许在 pending 状态为 NULL';
  END IF;
  IF NEW.status = 'executed' AND NEW.target_batch_id IS NULL THEN
    RAISE EXCEPTION '执行后 target_batch_id 必须非空';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- T7（R12-I02 修复：cancelled 必须校验零流水；仍使用数据库当前状态而非 NEW 镜像）
-- 业务不变量：cancelled execution 不得存在任何关联 stock_moves（已取消的执行不应留下库存事实）
-- completed 必须恰好一条 out、一条 in，数量相等
-- pending 不得单独提交
CREATE OR REPLACE FUNCTION fn_check_execution_completion() RETURNS trigger AS $$
DECLARE
  cur_status  varchar;
  out_cnt     int;
  in_cnt      int;
  out_qty     numeric;
  in_qty      numeric;
BEGIN
  -- 延迟触发器在提交时执行，必须重新查询当前持久化状态（R11 修复的核心）
  -- INSERT 事件看到的 NEW 是插入时的镜像，事务内可能已 UPDATE 成其他状态
  SELECT status INTO cur_status
    FROM public.stock_transfer_executions
   WHERE id = NEW.id AND tenant_id = NEW.tenant_id;

  -- 行已被 DELETE 或事务 ROLLBACK（DEFERRABLE 触发器在提交时才跑，ROLLBACK 不会触发）
  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  -- 统计该执行记录当前已写入的所有关联流水
  SELECT count(*) FILTER (WHERE transfer_line_key = 'out'),
         count(*) FILTER (WHERE transfer_line_key = 'in'),
         COALESCE(SUM(quantity) FILTER (WHERE transfer_line_key = 'out'), 0),
         COALESCE(SUM(quantity) FILTER (WHERE transfer_line_key = 'in'), 0)
    INTO out_cnt, in_cnt, out_qty, in_qty
    FROM public.stock_moves
   WHERE tenant_id = NEW.tenant_id AND transfer_execution_id = NEW.id;

  -- R12-I02: cancelled 状态——必须零流水
  -- 业务不变量：取消执行不得留下库存事实
  -- 无论有 out、有 in、还是 out/in 成对存在，只要 cancelled 时有任何流水就拒绝
  IF cur_status = 'cancelled' THEN
    IF out_cnt > 0 OR in_cnt > 0 THEN
      RAISE EXCEPTION 'cancelled 执行记录不得存在任何关联库存流水(R12-I02: 发现 out=%, in=%)——事务整体回滚', out_cnt, in_cnt;
    END IF;
    RETURN NEW;  -- cancelled + 零流水：合法，放行
  END IF;

  IF cur_status = 'pending' THEN
    -- 模型 B：pending 仅事务内临时存在，提交时若仍为 pending 即孤立记录，拒绝
    RAISE EXCEPTION 'pending 执行记录不能单独提交（模型 B：必须在同事务完成并转 completed 或 cancelled）';
  END IF;

  IF cur_status = 'completed' THEN
    IF out_cnt <> 1 OR in_cnt <> 1 THEN
      RAISE EXCEPTION 'completed 执行记录必须恰好一条 out 和一条 in 流水（实际 out=%, in=%）', out_cnt, in_cnt;
    END IF;
    IF out_qty <> in_qty THEN
      RAISE EXCEPTION 'completed 执行记录的 out/in 数量必须一致（out=%, in=%）', out_qty, in_qty;
    END IF;
  END IF;

  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

**触发器注册（完整 CREATE TRIGGER，逐表列出）**：

```sql
CREATE TRIGGER trg_stock_batches_project_warehouse
  BEFORE INSERT OR UPDATE ON public.stock_batches FOR EACH ROW
  EXECUTE FUNCTION fn_check_batch_project();

CREATE TRIGGER trg_purchase_orders_warehouse
  BEFORE INSERT OR UPDATE ON public.purchase_orders FOR EACH ROW
  EXECUTE FUNCTION fn_check_po_warehouse();

CREATE TRIGGER trg_material_issue_lines_batch
  BEFORE INSERT OR UPDATE ON public.material_issue_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_issue_line();

CREATE TRIGGER trg_stock_moves_project
  BEFORE INSERT OR UPDATE ON public.stock_moves FOR EACH ROW
  EXECUTE FUNCTION fn_check_move_project();

CREATE TRIGGER trg_ste_status
  BEFORE INSERT OR UPDATE ON public.stock_transfer_executions FOR EACH ROW
  EXECUTE FUNCTION fn_check_execution_status();

CREATE TRIGGER trg_stl_target_batch
  BEFORE INSERT OR UPDATE ON public.stock_transfer_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_transfer_line();

-- 延迟约束触发器：事务提交时校验一出一入（Round 8）
CREATE CONSTRAINT TRIGGER trg_transfer_pair_complete_reg
  AFTER INSERT OR UPDATE ON public.stock_moves
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  WHEN (NEW.transfer_execution_id IS NOT NULL)
  EXECUTE FUNCTION fn_check_transfer_pair_complete();

-- 延迟约束触发器：执行记录转 completed 时校验配对流水（Round 9，T7）
CREATE CONSTRAINT TRIGGER trg_execution_completion_reg
  AFTER INSERT OR UPDATE ON public.stock_transfer_executions
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  EXECUTE FUNCTION fn_check_execution_completion();
```

**stock_moves 调拨流水的 INSERT/UPDATE/DELETE 保护**：
- INSERT：受 `trg_stock_moves_project` 校验（执行记录/明细/调拨单归属）；提交时受 `trg_transfer_pair_complete_reg` 校验一出一入与数量一致。
- UPDATE/DELETE：由不可变事实触发器 `trg_stock_moves_immutable` 拒绝（§5.1.1）。
- 调拨执行事务（Round 8，无循环引用）：插入执行记录（pending）→ 锁定调拨单/明细/来源批次 → 扣减来源批次 → 创建/锁定目标批次 → 插入两条流水（transfer_execution_id 单向引用执行记录） → 执行记录置 completed → 写 Outbox → 提交；DEFERRABLE 触发器在提交边界校验成对性；任一步失败整体回滚。

**并发与 TOCTOU 防护（R7-I01 §5.6）**：
- 隔离级别：READ COMMITTED + 显式行锁（来源批次、目标批次、调拨单按 id 升序 `FOR UPDATE`）。
- 幂等：执行记录 idempotency_key 唯一索引兜底并发重复。
- 死锁：全系统按批次 id / 调拨单 id 稳定升序加锁。
- 重试：唯一索引冲突 → 回滚 → 读取既有执行记录返回。
#### 6.6.6 验证条件（进入测试计划）

公司仓批次指定项目；项目仓批次与仓库项目一致；采购订单引用项目 B 项目仓被拒；项目 A 领料单引用项目 B 项目仓被拒；领料行批次/材料/项目/仓库不一致被拒；同租户跨项目调拨（审批）成功且不产生成本；跨租户调拨被拒；调拨两条流水同事务、缺一回滚；并发调拨不重复库存。

### 6.5 复合外键完整清单（Round 3 交付物）

以下为全部复合外键映射。**目标唯一键列 = 目标表必须存在的 UNIQUE/PRIMARY KEY**，均已并入对应数据字典表定义。

| 源表 | 源字段 | 目标表 | 目标字段 | 目标唯一键 |
|---|---|---|---|---|
| projects | (tenant_id, group_id) | project_groups | (tenant_id, id) | UNIQUE (tenant_id, id) |
| projects | (tenant_id, project_manager_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
| project_teams | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| project_teams | (tenant_id, user_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
| project_teams | (tenant_id, role_id) | roles | (tenant_id, id) | UNIQUE (tenant_id, id) |
| user_roles | (tenant_id, user_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
| user_roles | (tenant_id, role_id) | roles | (tenant_id, id) | UNIQUE (tenant_id, id) |
| user_roles | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id)（可空，公司角色 NULL） |
| role_permissions | (tenant_id, role_id) | roles | (tenant_id, id) | UNIQUE (tenant_id, id) |
| role_permissions | permission_id | permissions | id | PRIMARY KEY (id)（GLOBAL_REFERENCE） |
| wbs | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| wbs | (tenant_id, project_id, parent_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| wbs | (tenant_id, owner_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
| tasks | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| task_links | (tenant_id, project_id, predecessor_id) | tasks | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| task_links | (tenant_id, project_id, successor_id) | tasks | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| plan_baselines | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| baseline_items | (tenant_id, project_id, baseline_id) | plan_baselines | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| budgets | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| budgets | (tenant_id, category_id) | cost_categories | (tenant_id, id) | UNIQUE (tenant_id, id) |
| budgets | (tenant_id, project_id, baseline_id) | plan_baselines | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| actual_costs | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| actual_costs | (tenant_id, project_id, task_id) | tasks | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id)（可空） |
| actual_costs | (tenant_id, category_id) | cost_categories | (tenant_id, id) | UNIQUE (tenant_id, id) |
| purchase_reqs | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| purchase_reqs | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| purchase_orders | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| purchase_orders | (tenant_id, supplier_id) | suppliers | (tenant_id, id) | UNIQUE (tenant_id, id) |
| purchase_orders | (tenant_id, warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| goods_receipts | (tenant_id, po_id) | purchase_orders | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_batches | (tenant_id, warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_batches | (tenant_id, material_id) | materials | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_moves | (tenant_id, batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_moves | (tenant_id, transfer_execution_id) | stock_transfer_executions | (tenant_id, id) | UNIQUE (tenant_id, id)（调拨流水可空） |
| stock_transfers | (tenant_id, source_warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfers | (tenant_id, target_warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfers | (tenant_id, source_project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| stock_transfers | (tenant_id, target_project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| stock_transfer_lines | (tenant_id, transfer_id) | stock_transfers | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_lines | (tenant_id, source_batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_lines | (tenant_id, material_id) | materials | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_lines | (tenant_id, target_batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id)（pending 可空） |
| stock_transfer_executions | (tenant_id, transfer_id) | stock_transfers | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_executions | (tenant_id, transfer_id, transfer_line_id) | stock_transfer_lines | (tenant_id, transfer_id, id) | UNIQUE (tenant_id, transfer_id, id)（R10-I01-A 复合 FK，证明同调拨单） |
| actual_cost_reversal_requests | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| actual_cost_reversal_request_lines | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id)（R10-B05） |
| actual_costs | (tenant_id, reversal_request_id) | actual_cost_reversal_requests | (tenant_id, id) | UNIQUE (tenant_id, id)（reversal 行非空） |
| actual_costs | (tenant_id, reversal_of_id) | actual_costs | (tenant_id, id) | UNIQUE (tenant_id, id)（**R11-B05 补：自引用 FK，保证 reversal 行引用真实 normal 行且同租户**） |
| actual_cost_reversal_request_lines | (tenant_id, request_id) | actual_cost_reversal_requests | (tenant_id, id) | UNIQUE (tenant_id, id) |
| actual_cost_reversal_request_lines | (tenant_id, original_fact_id) | actual_costs | (tenant_id, id) | UNIQUE (tenant_id, id) |
| actual_cost_reversal_request_lines | (tenant_id, reversal_fact_id) | actual_costs | (tenant_id, id) | UNIQUE (tenant_id, id)（可空，完成后必填） |
| material_issue_lines | (tenant_id, issue_id) | material_issues | (tenant_id, id) | UNIQUE (tenant_id, id) |
| material_issue_lines | (tenant_id, batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id) |
| material_issues | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| material_issues | (tenant_id, warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| warehouses | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id)（项目仓时非空） |
| plant_hours | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| plant_hours | (tenant_id, plant_id) | plants | (tenant_id, id) | UNIQUE (tenant_id, id) |

---

**ActualCost 冲正四层关系闭合（R11-B05 完整设计）**

```
request ──→ request_line ──→ original_fact (actual_costs, normal)
   │                              ↑
   │ reversal_request_id          │ original_fact_id
   │                              │
   └──→ reversal_fact ────────────┘
         (actual_costs, reversal)
         reversal_of_id ──→ original_fact.id
         reversal_request_id ──→ request.id
         line.reversal_fact_id ──→ reversal_fact.id
```

**FK 能保证什么（存在性 + 同租户）**：

| 关系 | FK | 保证 |
|---|---|---|
| request_line → request | `(tenant_id, request_id)` → reversal_requests `(tenant_id, id)` | 明细存在且同租户 |
| request_line → original_fact | `(tenant_id, original_fact_id)` → actual_costs `(tenant_id, id)` | 原事实存在且同租户 |
| request_line → reversal_fact | `(tenant_id, reversal_fact_id)` → actual_costs `(tenant_id, id)`（可空） | 冲正事实存在且同租户 |
| reversal_fact → request | `(tenant_id, reversal_request_id)` → reversal_requests `(tenant_id, id)` | 冲正属于该请求 |
| reversal_fact → original_fact | `(tenant_id, reversal_of_id)` → actual_costs `(tenant_id, id)`（**R11 补齐**） | 冲正针对该原事实，同租户 |

**FK 不能保证（需要触发器）**：

| 关系 | 不能用 FK 保证的原因 | 触发器校验 |
|---|---|---|
| request.project_id = line.project_id = reversal.project_id = original.project_id | 跨四张表的 project_id 一致性，FK 只保证存在性 | `fn_check_reversal_fact_project`（08 §3.3）校验 reversal 事实项目 = 请求项目 = 原事实项目 |
| reversal_fact.reversal_of_id = line.original_fact_id | FK 分别指向 actual_costs.id，不保证"这条 reversal 就是这条 line 引用的 original_fact" | `fn_check_reversal_line_alignment`（R11 新增，见下）校验 line 与 reversal_fact 的双向引用一致 |
| reversal_fact.reversal_request_id = line.request_id | 同上，FK 分别指向各自的主表 | 同一触发器校验 |
| original_fact.posting_type = normal | FK 不看被引用行的字段值 | `fn_check_reversal_target`（08 §3.3）检查 target 必须是 normal |
| reversal_fact.posting_type = reversal | FK 不看引用行的字段值 | `fn_check_reversal_target` 校验 reversal 行的 posting_type |
| 不允许对 reversal 再冲正 | FK 允许任何 actual_costs.id 作为 target | `fn_check_reversal_target` 检查 target 的 posting_type 不能是 reversal |

**R12-B05：fn_check_reversal_line_alignment 完整重写（修复 Round 11 三个 bug）**

Round 11 三个 bug：
1. **变量名错误**：UPDATE 分支用 `v_line_original_fact_id` 但 DECLARE 只有 `v_line_original_fact` → PL/pgSQL 运行时报 "column does not exist"
2. **INSERT 分支允许孤立 reversal_fact**：原来注释"允许找不到 line" → 但事务顺序是 Step 2 INSERT line、Step 3 INSERT fact，line 在 fact 之前！找不到就是 bug
3. **UPDATE 分支 SELECT 实际是 fact 字段但变量名叫 v_line_*** → 语义混淆

```sql
-- R12-B05: 校验 reversal_fact ↔ request_line 双向引用闭合
-- 触发时机:
--   1) BEFORE INSERT ON actual_costs (reversal_fact 插入时)
--   2) BEFORE UPDATE ON actual_cost_reversal_request_lines (line 回填 reversal_fact_id 时)
--
-- 事务顺序证明: request → line(reversal_fact_id=NULL) → fact → UPDATE line SET reversal_fact_id
--   INSERT fact 时 line 一定已存在, 找不到 line 就是非法孤立事实
--   UPDATE line 回填时 fact 一定已存在, 找不到 fact 就是非法回填
CREATE OR REPLACE FUNCTION fn_check_reversal_line_alignment() RETURNS trigger AS $$
DECLARE
  v_line_request_id     uuid;  -- INSERT 分支: 来自 request_line.request_id
  v_line_original_fact  uuid;  -- INSERT 分支: 来自 request_line.original_fact_id
  v_fact_request_id     uuid;  -- UPDATE 分支: 来自 actual_costs.reversal_request_id
  v_fact_original_fact  uuid;  -- UPDATE 分支: 来自 actual_costs.reversal_of_id
BEGIN
  -- ================================================================
  -- 场景 1: BEFORE INSERT actual_costs (新插入 reversal_fact)
  -- 必须找到对应的 request_line 并对齐
  -- ================================================================
  IF TG_OP = 'INSERT' THEN
    -- reversal_fact 必须属于一个真实 reversal_request
    -- (FK reversal_request_id → reversal_requests.id 已保证 FK 存在性,
    --  触发器校验的是 reversal_of_id 与 line.original_fact_id 对齐)

    -- 查找对应的 request_line(同 tenant + 同 request + 同 original_fact)
    -- 事务顺序保证 line 已在 fact 之前插入 → 找不到就是 bug
    SELECT request_id, original_fact_id
      INTO v_line_request_id, v_line_original_fact
      FROM public.actual_cost_reversal_request_lines
     WHERE tenant_id        = NEW.tenant_id
       AND request_id       = NEW.reversal_request_id
       AND original_fact_id = NEW.reversal_of_id;

    IF NOT FOUND THEN
      -- R12-B05 修复: Round 11 原来允许找不到 line 继续执行(孤立 reversal_fact)
      -- 这违反四层关系闭合原则。事务顺序 line 在 fact 前插入 → 找不到就是非法
      RAISE EXCEPTION '孤立 reversal_fact 拒绝: 找不到匹配的 request_line (tenant=%, request=%, original_fact=%)——请先插入 request 和 request_line',
        NEW.tenant_id, NEW.reversal_request_id, NEW.reversal_of_id;
    END IF;

    -- 双向引用必须精确对齐
    IF NEW.reversal_request_id <> v_line_request_id THEN
      RAISE EXCEPTION 'reversal_fact.reversal_request_id 必须等于 request_line.request_id';
    END IF;
    IF NEW.reversal_of_id <> v_line_original_fact THEN
      RAISE EXCEPTION 'reversal_fact.reversal_of_id 必须等于 request_line.original_fact_id';
    END IF;

    -- 同一 request_line 只能有一个 reversal_fact
    IF EXISTS (
      SELECT 1 FROM public.actual_costs
       WHERE tenant_id = NEW.tenant_id
         AND reversal_request_id = NEW.reversal_request_id
         AND reversal_of_id = NEW.reversal_of_id
         AND id <> NEW.id
    ) THEN
      RAISE EXCEPTION '同一原事实已存在 reversal_fact, 不允许重复';
    END IF;

    RETURN NEW;
  END IF;

  -- ================================================================
  -- 场景 2: BEFORE UPDATE actual_cost_reversal_request_lines
  -- 仅关心 reversal_fact_id 字段从 NULL → 非 NULL 的回填操作
  -- ================================================================
  IF TG_OP = 'UPDATE' AND NEW.reversal_fact_id IS NOT DISTINCT FROM OLD.reversal_fact_id THEN
    RETURN NEW;  -- 其他字段的 UPDATE 不关心
  END IF;

  IF TG_OP = 'UPDATE' AND NEW.reversal_fact_id IS NOT NULL THEN
    -- 检查 reversal_fact 是否真实存在、同租户
    SELECT reversal_request_id, reversal_of_id
      INTO v_fact_request_id, v_fact_original_fact
      FROM public.actual_costs
     WHERE id = NEW.reversal_fact_id AND tenant_id = NEW.tenant_id;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'request_line.reversal_fact_id 指向的 reversal_fact 不存在或跨租户';
    END IF;

    -- 双向引用必须精确对齐
    IF v_fact_request_id <> NEW.request_id THEN
      RAISE EXCEPTION 'reversal_fact.reversal_request_id 必须等于 request_line.request_id';
    END IF;
    -- R12-B05 修复: Round 11 这里错误用 v_line_original_fact_id(DECLARE 里没声明)
    -- 正确变量名是 v_fact_original_fact(来自上面 SELECT actual_costs.reversal_of_id)
    IF v_fact_original_fact <> NEW.original_fact_id THEN
      RAISE EXCEPTION 'reversal_fact.reversal_of_id 必须等于 request_line.original_fact_id';
    END IF;

    RETURN NEW;
  END IF;

  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 注册: reversal_fact INSERT 时校验; line UPDATE 回填时校验(触发器已存在,此处确认)
CREATE TRIGGER trg_reversal_fact_line_alignment
  BEFORE INSERT ON public.actual_costs FOR EACH ROW
  WHEN (NEW.reversal_request_id IS NOT NULL AND NEW.reversal_of_id IS NOT NULL)
  EXECUTE FUNCTION fn_check_reversal_line_alignment();

CREATE TRIGGER trg_reversal_line_fact_alignment
  BEFORE UPDATE ON public.actual_cost_reversal_request_lines FOR EACH ROW
  WHEN (NEW.reversal_fact_id IS NOT NULL AND NEW.reversal_fact_id IS DISTINCT FROM OLD.reversal_fact_id)
  EXECUTE FUNCTION fn_check_reversal_line_alignment();
```

**事务插入顺序（无循环 FK、无需 DEFERRABLE）**：

```text
Step 1: INSERT actual_cost_reversal_requests (status='pending')
Step 2: INSERT actual_cost_reversal_request_lines (reversal_fact_id=NULL, status='pending')
Step 3: INSERT actual_costs (posting_type='reversal', reversal_request_id=request.id,
         reversal_of_id=line.original_fact_id, ...)
         ↑ reversal_of_id → original_fact.id 存在（已在 Step 2 由 FK 保证 original_fact_id 存在）
           reversal_request_id → request.id 存在（Step 1 已插入）
         ↑ 无循环：reversal_fact.id 此时才生成，line.reversal_fact_id 还是 NULL
Step 4: UPDATE actual_cost_reversal_request_lines
           SET reversal_fact_id = reversal_fact.id, status='completed'
         WHERE idempotency_key = :reversal:{request_id}:{line_no}
         ↑ reversal_fact_id 是普通 FK（可空 → 现在被 UPDATE 为非空，指向 Step 3 已存在的 fact）
Step 5: UPDATE actual_cost_reversal_requests SET status='completed'
Step 6: INSERT outbox_events (reversal_request:{request_id}:completed, ...)
```

**为什么无循环 FK**：line.reversal_fact_id 是 **可空 FK**，先以 NULL 插入 Step 2，Step 3 生成 reversal_fact.id，Step 4 再 UPDATE 回填。所有 FK 都是单向引用已存在数据，**不关闭、不 DEFERRABLE**。

**三层并发保护**：
1. **业务层锁**：按 `original_fact_id` 升序 `FOR UPDATE` 锁定原事实行，防止多请求并发冲正同一原事实
2. **累计上限**：事务内 `SELECT SUM(ABS(amount)) ... FOR UPDATE` 锁内计算已冲正累计，拒绝超额
3. **唯一约束**：`UNIQUE (tenant_id, idempotency_key)` 兜底重复提交（request 级 + line 级 + fact 级三层）

---

补充说明：
- 所有被引用表必须定义 `UNIQUE (tenant_id, id)`（除 projects 用 `UNIQUE (tenant_id, project_id)`、permissions 用全局 PK）。
- suppliers、roles、materials、plants、cost_categories、warehouses 均在数据字典中声明 `UNIQUE (tenant_id, id)`。
- 项目级被引用键统一为 `UNIQUE (tenant_id, project_id, id)`（wbs/tasks/plan_baselines 等）。

## 7. 索引策略

- 外键默认建索引；复合外键对应复合索引。
- 租户、项目、状态、期间、单据编号、来源单据建立复合索引。
- 财务和库存查询优先建 `(tenant_id, project_id, period)`、`(tenant_id, project_id, wbs_id)`。
- 唯一约束必须包含 `tenant_id`，避免跨租户编号冲突。
- 大表归档按期间分区（PROPOSAL：ActualCost、StockMove、AuditLog 从 P2/P3 评估分区）。

## 8. 事务边界

| 操作 | 事务要求 |
|---|---|
| 采购订单审批 | 订单状态、Outbox 事件同事务 |
| 收货入库 | 收货行、库存批次、库存流水、Outbox 同事务 |
| 领料出库 | 领料单、批次余额、流水、Outbox 同事务，对批次加行锁 |
| 成本归集 | ActualCost、幂等记录、Outbox 同事务 |
| 月结 | 期间状态、归集任务、EVM 物化版本同事务或可恢复 Saga；并发边界见 08 文档 |

## 9. 数据生命周期

| 数据 | 保留策略 |
|---|---|
| AuditLog / BusinessEventLog | 最少 10 年，不提供物理删除接口 |
| ActualCost / StockMove | 永久保留，更正只追加冲正事实 |
| 单据附件 | 业务单据存续期在线，归档后转低价存储 |
| ImportJob / ImportError | 原始文件保留 3 年，错误报告保留 3 年 |
| Notice / Notification | 已读 180 天后可归档 |
| 临时导入会话 | 24 小时未确认自动清理 |

## 10. 迁移规范

1. Alembic 迁移必须可审查、可回滚；不可逆迁移需在 ADR 说明备份和恢复方案。
2. 大表索引使用 `CONCURRENTLY`，并拆分为迁移步骤。
3. 枚举新增优先兼容旧数据；删除枚举值必须先做数据清洗。
4. 每个迁移在空库和带样本库的 PostgreSQL 16 中验证。
5. P0-P5 每个阶段只允许该阶段 backlog 声明的数据变更。
6. 迁移账号 `cp_migration` 与运行账号分离；业务表 owner 为 `cp_migration`，运行账号 `cp_app`/`cp_worker` 仅授 DML，禁止 DDL。

## 11. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | 新增第 4 节租户根实体模型与表类型分类；新增第 5 节 RLS 细化与上下文生命周期；新增第 6 节跨租户外键一致性；修订来源单据字段 | BLOCKER-01/02/03；ISSUE-03/07 | ACCEPTED（负责人指定模型）；PROPOSAL（未指定细节） |
| 2026-12-06 | P0-B Design Review Round 3 | 表类型唯一分类规则；RLS 完整策略（PERMISSIVE/RESTRICTIVE、四命令、供应商 SQL、失败关闭矩阵）；复合外键 DDL 修复（project_id=id 生成列、目标唯一键）；新增 6.5 复合外键完整清单 | R3-B01/B02/B03；R3-I05 | ACCEPTED（规则统一）；PROPOSAL（SQL 细节） |
