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
| `cp_audit_ro` | 只读审计账号 | 禁止 | **否（AUDIT-D1 方案 A 已批准）** | 仅 SELECT；无 BYPASSRLS；RLS 限租户/项目；无有效上下文 fail-closed |
| `cp_admin` | 数据库管理员 | 允许 | 允许 | 极少使用，不得作为应用账号 |

约束：
- 普通应用运行账号 `cp_app` / `cp_worker` **不得**成为业务表所有者或超级用户，**禁止** `BYPASSRLS`。
- 表所有者与运行账号分离；所有业务表启用 `FORCE ROW LEVEL SECURITY`。
- 迁移账号 `cp_migration` 是业务表所有者，可绕过 RLS，但仅在迁移窗口使用；迁移脚本不得写入业务数据。
- **AUDIT-D1（负责人已批准方案 A）**：`cp_audit_ro` **不具有 BYPASSRLS**，仅 SELECT，行可见性受 RLS 约束（tenant/project），必须使用已验证上下文，无有效上下文 fail-closed。不得用作跨租户导出账号或 API/Worker 共享账号。历史文档中“允许 BYPASSRLS / 仍受 RLS”的矛盾仅作为历史问题保留在审计证据中，不再代表当前权威设计。方案 B（BYPASSRLS 跨租户导出）**NOT APPROVED / DEFERRED**；未来独立导出通道需另建角色、独立凭据/部署/授权/日志/告警。见 `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`。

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
- `FORCE ROW LEVEL SECURITY` 对所有业务表生效；仅 `cp_migration`（owner）可绕过；`cp_audit_ro` 无 BYPASSRLS，不用于日常业务写入。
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
-- R13-B01 方案 B：updated_at 不授予 cp_worker 列级 UPDATE，由 BEFORE UPDATE 触发器统一维护
-- （见下方 fn_set_outbox_updated_at），Worker SQL 不再显式写 updated_at。
-- 明确拒绝方案 A：若把 updated_at 纳入列级 GRANT，cp_worker 可任意回填历史时间，破坏审计时间线。

REVOKE UPDATE ON public.outbox_events FROM PUBLIC;
REVOKE UPDATE ON public.business_event_logs FROM PUBLIC;
-- cp_app 对 outbox_events 无 UPDATE（投递完全由 cp_worker 写）
REVOKE UPDATE ON public.outbox_events FROM cp_app;
```

**R13-B01：updated_at 自动维护触发器（方案 B 核心；R14-B01 时间函数修正）**

**R14-B01：PostgreSQL 三类时间函数语义（租约判断的权威口径，全系统统一）**

| 函数 | 返回时间 | 事务内多次调用 | 是否反映等待行锁后的真实时钟 | 本系统用途 |
|---|---|---|---|---|
| `now()` / `transaction_timestamp()` | 当前事务**开始**时刻 | 恒定不变 | **否**——事务开始后等待行锁 N 秒，仍返回事务开始时间 | 仅用于 `created_at DEFAULT now()` 这类"记录创建事务时刻"的列默认值 |
| `statement_timestamp()` | 当前语句**开始**时刻 | 每条语句变化一次 | 部分——语句执行中等待锁不会推进，但不同语句不同 | 不用于租约 |
| `clock_timestamp()` | 函数**实际执行瞬间**的真实时钟 | 实时变化 | **是**——获得行锁、触发器真正执行时返回当下墙上时间 | **所有租约有效性比较统一使用** |

R14-B01 根因：R13 的租约比较全部使用 `now()`。当 Worker 事务在租约到期前开始、随后阻塞等待目标行行锁（其他事务持锁），获得锁时租约其实已经过期，但 `now()` 仍返回事务开始时间 → 过期 Worker 的失败/成功/dead UPDATE 通过检查，租约过期保护失效。R14 起，**触发器内全部租约比较与四条 Worker SQL 的 WHERE 租约谓词统一改用 `clock_timestamp()`**；`now()` 仅保留在列默认值等确实需要事务开始时间的位置，不得再出现在任何租约判断中。

```sql
-- BEFORE UPDATE 触发器：任何对 outbox_events 的合法 UPDATE 都由数据库统一刷新 updated_at。
-- 安全边界：
--   1. 函数 owner = cp_migration（表 owner），cp_worker 无需 updated_at 列权限即可间接触发；
--      触发器函数以表 owner 权限执行 updated_at 赋值，但只改这一个系统列，不放大其他列权限。
--   2. cp_worker 的列级 GRANT 仍只含 6 个状态字段，无法直接 SET updated_at = 任意历史时间。
--   3. 该触发器在 fn_check_outbox_status_update 之前执行（按触发器名字母序，同 BEFORE ROW 级别）；
--      先强制 NEW.updated_at = clock_timestamp()，再由状态机触发器校验业务字段，二者职责分离。
--   R14-B01：updated_at 记录"该行被实际写入的瞬间"，改用 clock_timestamp()（获得行锁、
--      触发器真实执行的时刻），而非事务开始时刻 now()，与租约判断口径一致。
CREATE OR REPLACE FUNCTION fn_set_outbox_updated_at() RETURNS trigger AS $$
BEGIN
  NEW.updated_at := clock_timestamp();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_outbox_set_updated_at
  BEFORE UPDATE ON public.outbox_events FOR EACH ROW
  EXECUTE FUNCTION fn_set_outbox_updated_at();
-- 注册顺序：trg_outbox_set_updated_at（刷新时间）先于 trg_outbox_status_update（状态机校验），
-- PostgreSQL 同事件同级别触发器按名称排序执行。
```

> 选择方案 B 的证明：①领取/失败/成功/dead 四条 Worker SQL 均不再出现 `updated_at`，cp_worker 现有 6 列 GRANT 即可全部执行，无权限错误；②cp_worker 不获得 updated_at 列权限，不能回填历史时间；③终态事件仍由 `fn_check_outbox_status_update` 的终态拦截保证不可修改（时间触发器不改变状态机判定）。

字段白名单：

| 表 | 允许 Worker 更新的字段 | 永久禁止修改的字段 |
|---|---|---|
| outbox_events | status、retry_count、available_at、last_error、claim_token、lease_until | event_type、aggregate_type、aggregate_id、payload、tenant_id、created_at、id |
| business_event_logs | status、error_message、processed_at、retry_count | event_id、consumer、tenant_id、created_at、id |

> outbox_events 无 published_at 字段（投递成功时间由 status=published 与 updated_at 表达）；business_event_logs 无 last_error 字段（失败原因存 error_message）。

触发器白名单（第二道防线，防止绕过列级权限的直连 SQL）：

```sql
-- ==========================================================================
-- fn_check_outbox_status_update() — R13-B01 增强（租约时效 + OLD claim 独立验证）
-- 状态转换唯一权威表（所有 SQL、列级 GRANT、字段白名单必须与此一致）：
--
--   操作           OLD      NEW         claim_token       lease_until       retry_count
--   首次领取       pending  pending     NULL→设置(非NULL) NULL→设置(>now)   不变
--   过期重领       pending  pending     旧值→覆盖(非NULL) 旧(过期)→新(>now)  不变
--   投递失败       pending  pending     非NULL→清空       有效→清空          恰好 +1
--   投递成功       pending  published   非NULL→清空       有效→清空          不变
--   重试耗尽       pending  dead        非NULL→清空       有效→清空          不变
--   终态重写       published/dead 任意  拒绝              拒绝              拒绝
--
-- R13-B01 增强点：
--   1. 领取必须 NEW.lease_until > clock_timestamp()（R12 仅查 NOT NULL，可构造已过期租约）。
--   2. 首次领取要求 OLD.claim_token IS NULL；过期重领要求 OLD.lease_until < clock_timestamp()。
--   3. 失败/成功/dead 分支独立验证 OLD.claim_token 非空且 OLD.lease_until > clock_timestamp()，
--      即使调用者绕过 SQL WHERE 直接 UPDATE，触发器仍拒绝无有效 claim 的写入。
--   4. 身份边界：触发器只能校验"行上存在有效 claim 元数据"，无法证明当前会话就是
--      claim_token 的持有者（数据库不绑定 token 与会话身份）；Worker 身份匹配由
--      SQL 的 claim_token = :my_token 条件 + 连接凭据隔离共同保证，见函数末尾说明。
-- R14-B01 时间语义修正（关键）：
--   全部租约比较使用 clock_timestamp()（函数实际执行瞬间的真实时钟），禁止 now()。
--   根因：BEFORE UPDATE 行触发器在该行行锁获得后才执行；若事务在租约到期前 BEGIN、
--   随后阻塞等待行锁，获得锁时租约已过期，但 now()/transaction_timestamp() 仍返回
--   事务开始的旧时间，会错误放行旧 Worker。clock_timestamp() 在触发器真正运行时取值，
--   能正确识别"等待锁期间租约过期"，与四条 Worker SQL 的 WHERE 谓词口径完全一致。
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
  --    R13 完整校验：
  --      ✔ claim_token 非 NULL 且与 OLD 不同
  --      ✔ lease_until 非 NULL 且必须 > clock_timestamp()（R13 时效校验；R14 改真实时钟）
  --      ✔ retry_count 不变
  --      ✔ 不得修改 last_error
  --      ✔ 首次领取：OLD.claim_token IS NULL（无在途 claim）
  --      ✔ 过期重领：OLD.lease_until 已真实过期（OLD.lease_until < clock_timestamp()），且 claim 被替换
  -- ================================================================
  IF OLD.status = 'pending' AND NEW.status = 'pending'
     AND retry_diff = 0
     AND NEW.claim_token IS NOT NULL
     AND NEW.claim_token IS DISTINCT FROM OLD.claim_token THEN

    IF NEW.lease_until IS NULL THEN
      RAISE EXCEPTION '领取操作必须同时设置 lease_until';
    END IF;
    IF NEW.lease_until <= clock_timestamp() THEN
      RAISE EXCEPTION '领取的 lease_until 必须晚于当前真实时钟(clock_timestamp)，禁止构造已过期租约';
    END IF;
    IF NEW.last_error IS DISTINCT FROM OLD.last_error THEN
      RAISE EXCEPTION '领取操作不得修改 last_error';
    END IF;
    -- 首次领取 vs 过期重领的前置状态校验
    IF OLD.claim_token IS NULL THEN
      -- 首次领取：旧行不应存在租约
      IF OLD.lease_until IS NOT NULL THEN
        RAISE EXCEPTION '首次领取时旧租约必须为空';
      END IF;
    ELSE
      -- 过期重领：必须证明旧租约在真实时钟下已过期，否则说明前一个 claim 仍有效，禁止抢占
      IF OLD.lease_until IS NULL OR OLD.lease_until >= clock_timestamp() THEN
        RAISE EXCEPTION '旧 claim 租约仍有效，禁止重新领取（需等待 lease_until 真实过期）';
      END IF;
    END IF;

  -- 5) ================================================================
  --    场景 B: pending → pending (投递失败重试)
  --    R13 增强：独立验证 OLD claim 有效（非空 + 租约未过期），不依赖 SQL WHERE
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
    -- R13：触发器层独立校验旧租约有效性（防绕过 SQL WHERE 的直连 UPDATE）
    -- R14-B01：用 clock_timestamp()，事务等待行锁期间租约到期则在此被真实时钟拒绝
    IF OLD.lease_until IS NULL OR OLD.lease_until <= clock_timestamp() THEN
      RAISE EXCEPTION '投递失败要求持有未过期的有效 claim（OLD.lease_until 为空或已真实过期，含锁等待期间过期）';
    END IF;

  -- 6) ================================================================
  --    场景 C: pending → published / dead (终态转移)
  --    R13 增强：独立验证 OLD claim 有效（非空 + 租约未过期）
  -- ================================================================
  ELSIF NEW.status IN ('published', 'dead') THEN

    -- R13：终态转移必须来自一个有效 claim（触发器层独立验证）
    IF OLD.claim_token IS NULL THEN
      RAISE EXCEPTION '终态(%s)转移必须来自有效 claim，OLD.claim_token 为空', NEW.status;
    END IF;
    -- R14-B01：真实时钟校验；锁等待期间租约到期 → 在此拒绝旧 Worker 的 published/dead
    IF OLD.lease_until IS NULL OR OLD.lease_until <= clock_timestamp() THEN
      RAISE EXCEPTION '终态(%s)转移要求 OLD.lease_until 在真实时钟下未过期（可能在等待行锁期间过期）', NEW.status;
    END IF;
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
    RAISE EXCEPTION '非法 pending→pending 操作：既非合法领取也非合法失败重试（retry_diff=%, claim_old=%, claim_new=%）',
      retry_diff, OLD.claim_token, NEW.claim_token;
  END IF;

  -- 8) 统一 return：所有合法 UPDATE 都到此放行
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- R13-B01 身份安全边界声明（重要，不得夸大为"数据库能证明 Worker 身份"）：
--   触发器验证的是"该行当前是否附带未过期的 claim 元数据"，它无法知道当前数据库会话
--   对应哪个 Worker。claim_token 持有者身份由两层保证：
--     (a) Worker 投递 SQL 的 WHERE claim_token = :my_token —— 只有持令牌的会话能命中行；
--     (b) cp_worker 数据库凭据仅发放给 ARQ Worker 进程（pg_hba + 连接池 RESET ALL）。
--   若攻击者已获得 cp_worker 凭据并能读取 claim_token 列，则可伪造该令牌——这属于凭据
--   泄露威胁；它与 §5.3 的上下文 token 是两种独立令牌：claim_token 绑定行，上下文 token
--   绑定 backend/xact/session_user；两者都不把 app.* GUC 当作身份依据。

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
--    R13-B01：移除显式 updated_at（由 trg_outbox_set_updated_at 自动维护）
--    R14-B01：全部租约/可用时间判断改用 clock_timestamp()（真实时钟），
--             租约时长基于真实时钟起算，避免 now() 事务开始时间在锁等待后失真
-- ============================================================
UPDATE public.outbox_events
   SET claim_token  = gen_random_uuid(),
       lease_until  = clock_timestamp() + interval '30 seconds'
 WHERE id = (
         SELECT id FROM public.outbox_events
          WHERE tenant_id  = :tenant_id
            AND status     = 'pending'
            AND (lease_until IS NULL OR lease_until < clock_timestamp())  -- 无 claim 或租约真实过期
            AND available_at <= clock_timestamp()
          ORDER BY created_at
          LIMIT 1
          FOR UPDATE SKIP LOCKED
       )
   AND status = 'pending'
   AND (lease_until IS NULL OR lease_until < clock_timestamp())
 RETURNING id, claim_token;
-- 影响行数=0 表示被其他 Worker 抢先领取 或 租约未到期，放弃本轮
-- updated_at 由 BEFORE UPDATE 触发器自动刷新，cp_worker 无需该列权限

-- ============================================================
-- B. Worker 投递成功
--    语义：pending → published（终态）
--    前提：claim_token 匹配 且 lease_until > clock_timestamp()（R14-B01：真实时钟）
--    后置：清空 claim_token/lease_until → 后续任何 Worker（含旧持有者）无法再写
--    触发器识别：终态转移，claim_token 必须清空
--    R14-B01 关键场景：本事务在租约到期前开始，等待行锁期间租约到期，获得锁后
--      clock_timestamp() 已推进，WHERE 条件不满足 → 影响 0 行，旧 Worker 被拒绝；
--      即便绕过 WHERE，触发器内同样以 clock_timestamp() 二次拦截（双保险）。
-- ============================================================
UPDATE public.outbox_events
   SET status       = 'published',
       claim_token  = NULL,
       lease_until  = NULL,
       available_at = NULL
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND claim_token = :my_token        -- 必须持有有效 claim
   AND lease_until > clock_timestamp();            -- 租约在真实时钟下未过期
-- 影响行数=0 → claim 已失效（租约过/被新 Worker 重领/事件已被置终态），幂等放弃
-- updated_at 由触发器自动维护

-- ============================================================
-- C. Worker 投递失败
--    语义：pending → pending（释放 claim，retry_count 原子 +1，设置下次重试时间）
--    前提：claim_token 匹配 且 lease_until > clock_timestamp()（R14-B01：真实时钟）
--    后置：清空 claim_token/lease_until → 旧 Worker 不能再继续处理
--    触发器识别：retry_count 递增恰好 +1 且 claim 被清空 → 合法失败重试
--    R14-B01：available_at 下次可投递时间基于真实时钟起算，改用 clock_timestamp()
-- ============================================================
UPDATE public.outbox_events
   SET retry_count  = retry_count + 1,
       last_error   = :error_text,
       available_at = clock_timestamp() + interval '60 seconds',
       claim_token  = NULL,
       lease_until  = NULL
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND claim_token = :my_token
   AND lease_until > clock_timestamp();
-- updated_at 由触发器自动维护

-- ============================================================
-- D. 重试耗尽转 dead
--    语义：pending → dead（终态）
--    条件：同投递成功，额外要求 retry_count >= max_retries
-- ============================================================
UPDATE public.outbox_events
   SET status       = 'dead',
       claim_token  = NULL,
       lease_until  = NULL,
       available_at = NULL
 WHERE id          = :event_id
   AND tenant_id   = :tenant_id
   AND status      = 'pending'
   AND retry_count >= :max_retries
   AND claim_token = :my_token
   AND lease_until > clock_timestamp();   -- R14-B01：真实时钟，锁等待后过期即影响 0 行
-- updated_at 由触发器自动维护
```

---

**并发安全保证（逐条可证明）**：

| # | 保证 | 机制 |
|---|---|---|
| 1 | 仅一个 Worker 领取成功 | 子查询 `FOR UPDATE SKIP LOCKED` + 外层原子条件 UPDATE；PostgreSQL READ COMMITTED 下单行锁序列化竞争，只有一个能满足内外层条件 |
| 2 | Worker 崩溃可恢复 | `lease_until < clock_timestamp()` 条件让**真实过期**租约重新可领取；其他 Worker 重领不影响已投递事件（R14-B01：不用事务时间 now()） |
| 3 | 过期 Worker 无法写（含锁等待过期） | 投递成功/失败/dead SQL 都带 `lease_until > clock_timestamp()`；事务等待行锁期间租约到期，获得锁后真实时钟已推进 → 条件不满足 → 影响 0 行；触发器内以 clock_timestamp() 二次拦截 |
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
| BYPASSRLS | 仅 `cp_migration`；`cp_audit_ro` **无 BYPASSRLS**（AUDIT-D1 方案 A）；cp_app/cp_worker 禁止 |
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
-- R16-I01：策略只信任 fn_current_* 验证函数，不直接读取任何 app.* GUC。
CREATE POLICY project_scope_all ON public.actual_costs
  FOR ALL USING (
    tenant_id = fn_current_tenant_id()
    AND project_id = ANY(fn_current_project_scope())
  )
  WITH CHECK (
    tenant_id = fn_current_tenant_id()
    AND project_id = ANY(fn_current_project_scope())
  );
```

如个别表确需分层条件，只允许"租户 PERMISSIVE + 项目 RESTRICTIVE"组合（AND 语义），并在 DDL 注释中说明，禁止反向组合。

#### 5.2.1 各类表策略

| 表类型 | SELECT / UPDATE / DELETE USING | INSERT / UPDATE WITH CHECK | 说明 |
|---|---|---|---|
| TENANT_ROOT（companies） | `id = fn_current_tenant_id()` | 禁止 cp_app INSERT/UPDATE（由迁移/管理员维护） | 公司只能看到自己 |
| TENANT_LEVEL | `tenant_id = fn_current_tenant_id()` | 同左 | 单租户隔离 |
| PROJECT_LEVEL | `tenant_id = fn_current_tenant_id() AND project_id = ANY(fn_current_project_scope())` | 同左（写入项目必须在 scope 内） | 方案 A 单策略 |
| CONNECTION_TABLE | 按连接语义：租户 + 相关项目（如 project_teams 按 project_scope；user_roles 按租户 + 角色项目） | 同左 | 连接表策略由语义决定 |
| IMMUTABLE_FACT（项目事实） | 同 PROJECT_LEVEL | 同 PROJECT_LEVEL | actual_costs、stock_moves |
| IMMUTABLE_FACT（租户事件） | `tenant_id = fn_current_tenant_id()`（cp_worker 专用队列读取） | 同左 | outbox_events、business_event_logs |
| GLOBAL_REFERENCE（permissions） | 所有已认证连接可 SELECT（`true`） | 禁止 cp_app 写 | 权限点全局共享，只读 |

示例（TENANT_LEVEL）：

```sql
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users FORCE ROW LEVEL SECURITY;

CREATE POLICY users_tenant_scope ON public.users
  FOR ALL USING (tenant_id = fn_current_tenant_id())
  WITH CHECK (tenant_id = fn_current_tenant_id());
```

示例（CONNECTION_TABLE：project_teams）：

```sql
CREATE POLICY project_teams_scope ON public.project_teams
  FOR ALL USING (
    tenant_id = fn_current_tenant_id()
    AND project_id = ANY(fn_current_project_scope())
  )
  WITH CHECK (
    tenant_id = fn_current_tenant_id()
    AND project_id = ANY(fn_current_project_scope())
  );
```

#### 5.2.2 供应商范围策略（明确 SQL）

供应商会话上下文由 `security.app_contexts` 的 `supplier_id` 字段承载（R16-I01），供应商默认无项目浏览权；策略通过 `fn_current_supplier_id()` 读取，不直接读 GUC：

```sql
-- 供应商只能看到与本供应商相关的已发布单据
CREATE POLICY supplier_po_scope ON public.purchase_orders
  FOR SELECT USING (
    tenant_id = fn_current_tenant_id()
    AND supplier_id = fn_current_supplier_id()
    AND status IN ('sent', 'partially_received', 'received')
  );

CREATE POLICY supplier_quote_scope ON public.inquiry_quotes
  FOR SELECT USING (
    tenant_id = fn_current_tenant_id()
    AND supplier_id = fn_current_supplier_id()
  );

-- 供应商无任何策略允许读取 projects / wbs / budgets 等
```

供应商对 `projects`、`wbs`、`cost_*` 等表不授予任何策略；`FORCE ROW LEVEL SECURITY` 下默认 0 行。

#### 5.2.3 失败关闭场景矩阵

| 场景 | 上下文 | 行为 | 结果 |
|---|---|---|---|
| 缺失/无效上下文 token | `app.context_token` 未设置、非 UUID、或 registry 无匹配行 | `fn_current_*` 返回 NULL/false | SELECT 0 行；写入被拒；**失败关闭** |
| 上下文过期 | registry `expires_at <= statement_timestamp()` | `fn_current_*` 返回 NULL/false | 0 行 / 写入被拒 |
| 上下文跨事务重放 | registry `xact_id <> txid_current()` | `fn_current_*` 返回 NULL/false | 0 行 / 写入被拒 |
| 上下文跨连接重放 | registry `backend_pid <> pg_backend_pid()` | `fn_current_*` 返回 NULL/false | 0 行 / 写入被拒 |
| 空 project_scope（无项目授权） | registry 中 `project_scope='{}'` | 空数组，ANY 为假 | 0 行 / 写入被拒 |
| 项目范围越权（写入项目 B） | scope 只含 A | WITH CHECK 拒绝项目 B 行 | 写入被拒 |
| 供应商范围越权（读他人单据） | supplier_id 不匹配 | 策略不匹配 | 0 行 |
| UPDATE 修改 tenant_id/project_id | 新值不在上下文 | WITH CHECK 拒绝 | 更新失败；另加触发器禁止改写（见 5.4） |
| 多策略组合 | PERMISSIVE+PERMISSIVE | 按 5.2.0 方案 A 避免 OR 失效 | 单策略保证 AND 语义 |
| cp_app / cp_worker | 无 BYPASSRLS + FORCE RLS | 即使直接 SQL 也被策略过滤 | 无法绕过 |
| cp_audit_ro | 只读账号；无 BYPASSRLS；RLS 限 tenant/project | 用于审计查询 | 仅 SELECT；无有效上下文 fail-closed；不得跨租户导出 |

#### 5.2.4 角色权限边界（cp_app / cp_worker / cp_audit_ro）

- `cp_app`：业务表按表授权（默认 SELECT/INSERT，UPDATE/DELETE 仅授予可变主数据与单据表）；**不可变事实表无 UPDATE/DELETE**（见 §5.1.1 逐表矩阵）；无 DDL、无 `BYPASSRLS`、不是表 owner。
- `cp_worker`：与 cp_app 相同业务表授权；对 `outbox_events`/`business_event_logs` 仅有状态字段列级 UPDATE（白名单见 §5.1.2）；无 DDL。
- `cp_audit_ro`：仅 SELECT；**无 BYPASSRLS**（AUDIT-D1 方案 A 已批准）；行可见性由 RLS 限 tenant/project；必须使用已验证上下文，无有效上下文 fail-closed；不得用于跨租户导出或 API/Worker 共享账号。见 `CP_AUDIT_ROLE_ACCESS_DECISION.md`。
- 上下文权限（R16-I01）：cp_app / cp_worker / cp_audit_ro 仅获得 `public.fn_context_open / fn_context_close / fn_current_*` 的 EXECUTE；对 `security` schema 与 `security.app_contexts / app_context_secrets` **无 USAGE、无 SELECT、无 DML**。`cp_admin` 与 `PUBLIC` 无上下文函数 EXECUTE。`cp_migration` 拥有 `security` schema 与函数，但不调用业务上下文打开。

> 通用原则：**不存在"所有业务表完整 DML"的笼统授权**；每张表的 DML 范围以 §5.1.1/§5.1.2 逐表矩阵为准，可变表（主数据、单据、连接表）的 UPDATE/DELETE 由对应业务规则约束。

### 5.4 防改写上下文列（Round 3 新增）

所有带 `tenant_id` / `project_id` 的业务表增加触发器，拒绝 UPDATE 修改 `tenant_id`、`project_id`（数据迁移除外，由 cp_migration 执行）；RLS `WITH CHECK` 是第二道防线。

### 5.3 请求上下文生命周期与数据库层真实性（R16-I01 重写）

R15 之前的设计把 `app.tenant_id / app.project_scope / app.role_scope` 当成可信上下文，并把伪造归入“cp_app 凭据泄露”信任边界。R16 独立审查认定该解释不成立：**持有 cp_app 数据库连接的调用者可以直接 `SET`/`set_config` 任意自定义 GUC，数据库无法区分可信服务端与直接 SQL 调用者**。因此 R16 不再接受“GUC 由后端设置即可信”“只返回 boolean 所以安全”“只有凭据泄露才会伪造”等解释。

#### 5.3.1 真实性方案：受保护的上下文登记表 + 引导密钥

信任锚是一个**只由可信服务端持有、数据库内只存哈希的引导密钥**。数据库通过 `SECURITY DEFINER` 函数校验引导密钥，签发一次性上下文 token；token 绑定 `backend_pid + xact_id + session_user + expires_at`。RLS 与 SECURITY DEFINER 业务函数只读登记表，不读任何身份类 GUC。

```sql
-- 仅迁移/owner 可访问的私有 schema；应用角色无 USAGE
CREATE SCHEMA IF NOT EXISTS security AUTHORIZATION cp_migration;
REVOKE ALL ON SCHEMA security FROM PUBLIC;

-- pgcrypto 安装在 security schema，函数内用 security.digest 全限定调用；
-- 不得依赖调用者 search_path，也不得把 pgcrypto 放在 public 被同名函数遮蔽。
CREATE EXTENSION IF NOT EXISTS pgcrypto SCHEMA security;

-- 每个可信连接角色一条引导密钥哈希（明文只存在于服务端 secret manager）
CREATE TABLE security.app_context_secrets (
  role_name   name PRIMARY KEY,
  secret_hash bytea NOT NULL,
  rotated_at  timestamptz NOT NULL DEFAULT clock_timestamp()
);
REVOKE ALL ON security.app_context_secrets FROM PUBLIC;
ALTER TABLE security.app_context_secrets ENABLE ROW LEVEL SECURITY;
ALTER TABLE security.app_context_secrets FORCE ROW LEVEL SECURITY;
-- 不创建任何 policy：仅 owner(cp_migration, BYPASSRLS) 的 SECURITY DEFINER 函数可读

-- 上下文登记表：token 是唯一身份凭据；其余字段全部由数据库在 open 时写入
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
ALTER TABLE security.app_contexts ENABLE ROW LEVEL SECURITY;
ALTER TABLE security.app_contexts FORCE ROW LEVEL SECURITY;
-- 不创建 policy：应用角色既无表权限也无 policy；owner(cp_migration, BYPASSRLS) 绕过
```

**打开上下文（唯一签发入口）**：

```sql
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

  -- 以 session_user（登录角色）定位引导密钥；SECURITY DEFINER 内 current_user 是 owner，不能用
  SELECT s.secret_hash INTO v_stored
    FROM security.app_context_secrets s
   WHERE s.role_name = session_user::name;
  IF NOT FOUND THEN
    RAISE EXCEPTION '当前连接角色不允许打开上下文' USING ERRCODE = '42501';
  END IF;

  v_hash := security.digest(p_bootstrap_secret, 'sha256');  -- pgcrypto 安装于 security schema
  IF v_hash IS DISTINCT FROM v_stored THEN
    RAISE EXCEPTION '上下文引导密钥无效' USING ERRCODE = '28P01';
  END IF;

  -- 清理本 backend 旧上下文与全库过期上下文（owner 权限）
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
  TO cp_app, cp_worker, cp_audit_ro;
-- cp_admin / cp_migration 不授予业务上下文打开能力
```

**验证当前上下文（唯一读取入口）**：

```sql
-- 私有：安全解析 app.context_token；非法/缺失返回 NULL，绝不抛 22P02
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

-- 私有：按 token 读取登记行，并校验 backend/xact/session_user/过期
CREATE OR REPLACE FUNCTION security.fn_current_context()
RETURNS TABLE (tenant_id uuid, user_id uuid, project_scope uuid[], role_scope text, supplier_id uuid)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, security
AS $$
DECLARE v_token uuid;
BEGIN
  v_token := security.fn_context_token();
  IF v_token IS NULL THEN
    RETURN;  -- 空结果 = 无有效上下文，调用方 fail-closed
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

-- 公开辅助函数：策略与业务函数只调用它们，不直接读 GUC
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

-- 显式关闭（可选；xact 绑定已保证提交后失效）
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
  TO cp_app, cp_worker, cp_audit_ro;
GRANT EXECUTE ON FUNCTION public.fn_context_close(uuid) TO cp_app, cp_worker, cp_audit_ro;
-- cp_admin / PUBLIC 无任何 EXECUTE
```

#### 5.3.2 生命周期（必须在同一事务）

```text
1. BEGIN
2. token := public.fn_context_open(:bootstrap_secret, :tenant, :user, :scope, :role, :supplier, 300)
3. SELECT set_config('app.context_token', token::text, true)   -- 事务级；仅 bearer token
4. 业务 SQL（RLS 策略调用 fn_current_* → 查 registry）
5. COMMIT / ROLLBACK
6. （可选）public.fn_context_close(token)；连接归还前 RESET ALL
```

- **同一事务**：`fn_context_open` 会插入一行并记录 `txid_current()`；业务事务必须与 open 在同一事务。提交后 xact_id 变化，token 自动失效；回滚会撤销 open 插入，token 不存在。
- **连接池**：token 绑定 backend_pid + xact_id + session_user；换事务、换连接、换登录角色都无法复用。`RESET ALL` 是纵深防御，不是唯一保障。
- **一事务一 token**：禁止在同一事务内更换 token；`security.fn_current_context()` 标记 STABLE 的前提是 token 在事务内固定。
- **TTL 判定时钟（HOLD-001 修正）**：使用 `statement_timestamp()`，即当前 SQL 语句开始时刻。`now()`/`transaction_timestamp()` 固定于事务开始，长事务内不会推进，导致过期 token 仍有效；`clock_timestamp()` 是实时墙上时钟但为 VOLATILE，放进 STABLE 函数会破坏易变性契约并使同一语句内结果漂移。`statement_timestamp()` 为 STABLE，与函数属性相容，并能在事务 A 的下一条独立 SQL 语句开始时判定过期。代价是：在单条语句开始前仍有效的 token，可在该语句执行期间完成；这是以语句为边界的确定性语义。若未来要求语句执行中即时失效，必须改为 `clock_timestamp()` 并把函数标记 VOLATILE，另行评审。
- **登录角色**：必须直接以 cp_app / cp_worker / cp_audit_ro 登录并持有对应引导密钥；不得用 `SET ROLE` 从其他登录角色切换来调用 `fn_context_open`，否则 `session_user` 不匹配（这是有意的防提权设计）。
- **Worker**：`cp_worker` 使用自己的引导密钥打开上下文；不得使用 cp_app 密钥。
- **审计只读**：`cp_audit_ro` 使用自己的引导密钥打开只读上下文；**无 BYPASSRLS**（AUDIT-D1 方案 A 已批准），行可见性由 RLS 限 tenant/project，无有效上下文 fail-closed；不得用作跨租户导出账号。方案 B 未批准。见 `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`。

#### 5.3.3 权限与威胁边界

| 角色 | 业务 DML | context_open | fn_current_* | 真相表 | 说明 |
|---|---|---|---|---|---|
| cp_app | 按表授权 | 是（自己的密钥） | 是 | 无 | 业务服务 |
| cp_worker | 按表授权 | 是（自己的密钥） | 是 | 无 | 异步任务 |
| cp_audit_ro | 仅 SELECT | 是（自己的密钥，`role_scope='audit'`） | 是 | 无 | **无 BYPASSRLS**；RLS 限 tenant/project；无有效上下文 fail-closed；token 用于身份/操作关联，并参与 RLS |
| cp_admin | 无业务 DML | 否 | 否 | 无 | 维护/BYPASSRLS，不参与业务 |
| cp_migration | 迁移 DDL | 否 | 否 | owner | 拥有 schema/表/函数 |
| PUBLIC | 无 | 无 | 无 | 无 | - |

**不可接受的解释（R16 明确拒绝）**：只返回 boolean、GUC 由后端设置、cp_app 是内部账号、只有数据库凭据泄露、只校验 tenant、继续增加普通 GUC 字段——这些都不构成真实性证明。R16 的信任锚是“数据库凭据 + 仅服务端持有的引导密钥”双因素；只有数据库凭据不足以签发上下文。

**search_path 规则**：策略与业务函数在实施时必须用 `public.fn_current_*` 全限定名调用辅助函数（文档示例为可读性省略前缀）；cp_app / cp_worker / cp_audit_ro 不得在 `search_path` 包含的任何 schema 上拥有 CREATE；连接初始化固定 `SET search_path = pg_catalog, public`。否则同名函数可能遮蔽 `public.fn_current_*`，绕过上下文校验。

**残余风险（必须记录）**：
1. 引导密钥通过数据库参数传给 `fn_context_open`，必须使用 TLS、关闭参数日志（`log_parameter_max_length=0`），并由 secret manager 注入。
2. `pgcrypto` 必须安装在 `security` schema 并用 `security.digest` 全限定调用；不可用时方案 BLOCKED，不得退回明文比较或 GUC 信任。
3. 每行策略调用 `fn_current_context()` 有一次主键查找开销；P0-B 实施期可评估合并为单次上下文快照，但不得以性能为由退回 GUC。
4. 拥有 superuser/表 owner 的主体可读登记表/密钥哈希，属于数据库平台信任边界；不得把 superuser 当成普通应用调用者。
5. 引导密钥轮换需要双密钥窗口（旧 token 到期前保留旧哈希）；轮换策略由运维决定，不影响“无密钥不能签发”的结论。
6. **数据库不独立证明 `user_id` 属于 `tenant_id` 或用户确有 `project_scope`**：这些由可信服务端在调用 `fn_context_open` 前，从已认证会话与 `users / user_roles / project_teams` 计算。数据库保证的是“上下文由持有引导密钥的服务端签发，且 token 不可伪造、不可重放、不可跨连接复用”。若要求数据库独立验证用户-租户/项目归属，需在 `fn_context_open` 内增加成员校验，或引入签名上下文/外部 IdP；这是本方案的明确架构边界，不得伪称数据库已独立证明身份。
7. 连接池必须使用 session 或 transaction 模式；statement 模式可能在语句间切换 backend，破坏 `backend_pid` 绑定。`cp_audit_ro` **无 BYPASSRLS**（AUDIT-D1 方案 A），上下文 token 参与 RLS 行过滤；其引导密钥必须与业务密钥分开管理。实施仍受 AUDIT-D4 限制（仅设计批准，不授权 DDL）。见 `CP_AUDIT_ROLE_ACCESS_DECISION.md`。

#### 5.3.4 R16-I01 对象注册清单

| 对象 | 类型 | owner | 权限/用途 |
|---|---|---|---|
| `security.app_context_secrets` | table | cp_migration | 无应用角色授权；存引导密钥 SHA-256 |
| `security.app_contexts` | table | cp_migration | 无应用角色授权；存 token 登记行 |
| `ix_app_contexts_backend` | index | cp_migration | `(backend_pid)`，清理/定位 |
| `ix_app_contexts_expiry` | index | cp_migration | `(expires_at)`，过期清理 |
| `public.fn_context_open(...)` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_context_close(uuid)` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_current_tenant_id()` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_current_user_id()` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_current_project_scope()` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_is_company_admin()` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `public.fn_current_supplier_id()` | SECURITY DEFINER function | cp_migration | EXECUTE: cp_app, cp_worker, cp_audit_ro |
| `security.fn_context_token()` | SECURITY DEFINER function | cp_migration | 仅 definer 内部调用；无应用授权 |
| `security.fn_current_context()` | SECURITY DEFINER function | cp_migration | 仅 definer 内部调用；无应用授权 |

> 注意：`fn_context_open` 的第一个参数是引导密钥，实施时必须使用 TLS、关闭 SQL 参数日志，并由 secret manager 注入；不得把密钥写入 `app.*` GUC 或业务表。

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
| project_teams → projects/users | `(tenant_id, project_id)`、`(tenant_id, user_id)`（D-10 方案 A：`project_teams` 不设 `role_id`，无 `project_teams → roles` 外键） |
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
1. 锁定调拨单行（SELECT ... FOR UPDATE）并校验 status='approved'（跨项目调拨必须已审批；审批层级 PD-11 OPEN）
2. 锁定调拨明细行（SELECT ... FOR UPDATE）并校验 status='pending'
3. 在 pending 状态完成最终确认（quantity / target_batch_id / material_id / unit_cost 等，单独 UPDATE；R15-I03）
4. 插入执行记录（status=pending，idempotency_key 唯一）
5. 按来源批次 id 升序锁定来源批次（FOR UPDATE），校验余额充足
6. 创建或锁定目标批次（同租户/同物料/同目标仓库/同目标项目；自动创建用 DocumentSequence 编号）
7. 扣减来源批次、增加目标批次
8. 插入 transfer_out 流水（transfer_execution_id、transfer_line_key='out'；要求 execution=pending、line=pending）
9. 插入 transfer_in 流水（transfer_execution_id、transfer_line_key='in'；同上）
10. 更新执行记录 status='completed'
11. 单独 UPDATE 明细 SET status='executed'（该语句不得同时改任何业务字段；R15-I03）
12. 全部明细终态后，更新调拨单 status='executed'（存在 pending 明细则拒绝；有已执行明细/流水时取消被拒）
13. 写 Outbox 事件（同事务）
14. 提交事务 —— DEFERRABLE 约束触发器校验一出一入 + 数量/批次/物料/项目一致 + 明细↔执行↔流水双向闭合
```

- FK 插入顺序：execution（无流水 FK）→ 流水（FK → execution）单向，**无循环依赖、无需关闭约束**。
- 任一流水写入失败 → 整体回滚，无单边库存变化。
- Outbox 与两条流水同事务；失败无孤立事件。
- **Round 9 提交边界（R9-I01 §4.4/§4.6；R15-I03 扩展）**：步骤 8/9 只允许在 execution=pending 且 line=pending 时写入（`fn_check_move_project` 强制）；步骤 10 将 execution 置 completed；步骤 11 单独把明细置 executed；提交时三个 DEFERRABLE 约束触发器共同保证——`trg_execution_completion_reg` 校验 completed 必有恰好 out/in 各一条且流水字段与明细最终值一致，`trg_transfer_pair_complete_reg` 校验一出一入且数量一致，`trg_stl_execution_consistency_reg` 校验 executed 明细必有 completed execution + 一出一入、pending/cancelled 明细零非法流水。pending 执行记录或孤立 executed 明细均无法提交。

**并发与 TOCTOU（R8-I01 §5.5）**：
- 锁对象与锁顺序：调拨单 → 调拨明细 → 来源批次（按 id 升序）→ 目标批次；全系统一致。
- 同一幂等键并发：`UNIQUE (tenant_id, idempotency_key)` 兜底，冲突回滚后读取既有执行记录返回。
- 目标批次并发创建：`UNIQUE (tenant_id, project_id, warehouse_id, material_id, batch_no)` 兜底。
- 审批与执行竞争：执行事务锁定调拨单行校验 approved。
- 取消与执行竞争：取消锁定调拨单行并校验无 completed 执行记录。
- 隔离级别：READ COMMITTED + 显式行锁；死锁由稳定锁顺序规避。

**RLS（R10-I01-B 完整可执行策略）**：

策略只调用 §5.3.1 定义的已验证上下文辅助函数（`public.fn_current_tenant_id / fn_current_user_id / fn_current_project_scope / fn_is_company_admin / fn_current_supplier_id`），定义不在本节重复。

**信任边界（R16-I01 重写）**：

PostgreSQL 自定义 GUC 可以被任何拥有 `SET` 能力的会话设置，因此 `app.tenant_id / app.project_scope / app.role_scope` **不再是授权依据**。唯一授权来源是：

1. `security.app_contexts` 中由 `public.fn_context_open()` 签发的 token 行；
2. 该行绑定 `backend_pid + xact_id + session_user + expires_at`；
3. 签发前必须通过 `security.app_context_secrets` 的引导密钥哈希校验。

| 信任边界层 | 机制 |
|---|---|
| 数据库连接 | cp_app / cp_worker / cp_audit_ro 仅允许来自可信服务端（pg_hba.conf + TLS） |
| 上下文签发 | 服务端持有引导密钥，调用 `fn_context_open`；密钥只存哈希于 `security.app_context_secrets` |
| 上下文传递 | 只传随机 token（`app.context_token`，事务级）；tenant/scope/role 不通过 GUC 传递 |
| 上下文验证 | 每次策略调用经 `security.fn_current_context()` 校验 token、backend、xact、session_user、过期 |
| 连接池清理 | 事务结束自动失效；归还连接执行 `RESET ALL` 作为纵深防御 |
| 角色权限 | 应用角色对 `security.*` 无 USAGE/SELECT/INSERT/UPDATE/DELETE；只能 EXECUTE 公开函数 |

> 威胁模型（R16 更正）：攻击者仅拿到 cp_app 数据库凭据、但没有引导密钥时，**不能**签发上下文：设置 `app.tenant_id` 无效，设置随机 `app.context_token` 查不到登记行，直接 INSERT `security.app_contexts` 无表权限，调用 `fn_context_open` 因密钥哈希不匹配被拒。只有“数据库凭据 + 引导密钥”同时泄露，攻击者才能伪造上下文；这比 R15 的“仅凭据泄露即可伪造”显著收窄。RLS 仍不替代 API 认证，但已不再把直接 SQL 调用者默认为可信。

---

**stock_transfers（R11-I01 修复：INSERT/UPDATE/WITH CHECK/DELETE 全部补齐项目范围）**：

```sql
ALTER TABLE public.stock_transfers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_transfers FORCE ROW LEVEL SECURITY;

-- 读取：来源项目成员、目标项目成员、公司管理员可见
-- HOLD-001：以下 `TO cp_audit_ro` 策略按 AUDIT-D1 方案 A（无 BYPASSRLS、受 RLS 约束）编写；
-- 方案 B 未批准；PD-15 技术决定已作出（库存表项目级 RLS，2026-12-07），项目负责人签署待定；库存/调拨相关实施前必须完成独立设计及测试审查；AUDIT-D4 未授权 DDL。
-- R13-I01：显式 TO cp_app, cp_audit_ro（写角色 + 只读审计角色）；cp_worker 不含
CREATE POLICY stock_transfers_select ON public.stock_transfers FOR SELECT TO cp_app, cp_audit_ro
USING (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
);

-- R11 修复：INSERT 必须通过项目范围校验，不允许普通成员创建与自己完全无关的调拨
-- R13-I01：写操作显式 TO cp_app
CREATE POLICY stock_transfers_insert ON public.stock_transfers FOR INSERT TO cp_app
WITH CHECK (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
);

-- R11 修复：UPDATE USING（旧记录必须在项目范围）+ WITH CHECK（新记录租户内且调用者为参与方）
-- R13-I01：显式 TO cp_app
-- R15-I01 更正（Round 14 结论被独立审查证伪）：
--   本条 USING/WITH CHECK 的 OR 条件只证明"调用者是来源或目标某一端的参与方"，
--   它无法证明"新记录两端项目都在授权范围"，也不能比较 OLD/NEW。
--   例如 U1 仅属 P1，对 P1→P2 的 draft 执行 UPDATE 把 target_project_id 改成 P3：
--   NEW.source_project_id 仍是 P1，WITH CHECK 的 OR 依然成立 → RLS 单独无法拒绝。
--   PostgreSQL 的 WITH CHECK 只能看到 NEW，不能读取 OLD，因此"端点是否被改写"这一
--   迁移授权不能由 RLS 表达（见下方 R15-I01 专节）。
--   本策略保留其唯一可靠职责：租户边界 + 调用者是该行的参与方（行可见/可改的入口）。
--   端点（两端 project_id / warehouse_id）变更授权由 BEFORE UPDATE 触发器
--   fn_check_transfer_header_freeze() 独立判定（同时比较 OLD/NEW 两端 + 已验证项目范围），
--   触发器不可被 cp_app 关闭，是与 RLS 并列的第二道（也是决定性的）防线。
CREATE POLICY stock_transfers_update ON public.stock_transfers FOR UPDATE TO cp_app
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
-- R13-I01：显式 TO cp_app
-- R14-I01：原内联 NOT EXISTS (SELECT ... FROM stock_transfer_executions ...) 与
--   ste_select（其子查询又回引 stock_transfers）构成 RLS 策略相互递归，PostgreSQL 在
--   DELETE 求值时会无限递归（policy 引用的表再次触发本表 policy 链）。改为调用受控
--   SECURITY DEFINER 辅助函数 fn_transfer_has_completed_execution()，把"是否存在 completed
--   execution"的判断移出 RLS policy 表达式，彻底切断 policy 间递归（函数定义、调用者
--   校验与最小授权见下方 R14-I01 / R15-I02 专节；不是删除子查询、也不是移除 DELETE 策略，
--   业务不变量全部保留）。
CREATE POLICY stock_transfers_delete ON public.stock_transfers FOR DELETE TO cp_app
USING (
  tenant_id = fn_current_tenant_id()
  AND (
    fn_is_company_admin()
    OR source_project_id = ANY(fn_current_project_scope())
    OR target_project_id = ANY(fn_current_project_scope())
  )
  AND status IN ('draft', 'cancelled')
  AND NOT public.fn_transfer_has_completed_execution(stock_transfers.tenant_id, stock_transfers.id)
);

-- R13-I01：stock_transfers 表级授权（R12 遗漏，本轮补齐；与 lines/executions 两表对齐）
-- policy 不赋予任何权限，必须与表级 GRANT 同时成立 cp_app 才能实际写表
REVOKE ALL ON public.stock_transfers FROM PUBLIC;
REVOKE ALL ON public.stock_transfers FROM cp_worker;
REVOKE ALL ON public.stock_transfers FROM cp_audit_ro;
-- cp_app 可 SELECT/INSERT/UPDATE；DELETE 仅在 RLS delete policy 通过时成立
-- （draft/cancelled 且无 completed execution），DAC 与 RLS 两层交集生效
GRANT SELECT, INSERT, UPDATE, DELETE ON public.stock_transfers TO cp_app;
GRANT SELECT ON public.stock_transfers TO cp_audit_ro;
-- 不 GRANT TRUNCATE/REFERENCES/TRIGGER；cp_migration 作为表 owner 隐式持有，仅限维护窗口
```

---

**stock_transfer_lines（R11-I01 修复：INSERT/UPDATE 补齐经 transfer 继承的项目范围）**：

```sql
ALTER TABLE public.stock_transfer_lines ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.stock_transfer_lines FORCE ROW LEVEL SECURITY;

-- 读取：经 transfer_id 子查询继承调拨单的项目参与范围
-- 子查询中的 stock_transfers 受其自身 RLS 约束 → 形成"经调拨单继承"，无递归（策略不引用本表自身策略）
-- R13-I01：显式 TO cp_app, cp_audit_ro
CREATE POLICY stl_select ON public.stock_transfer_lines FOR SELECT TO cp_app, cp_audit_ro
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
-- R13-I01：显式 TO cp_app
CREATE POLICY stl_insert ON public.stock_transfer_lines FOR INSERT TO cp_app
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
-- R13-I01：显式 TO cp_app（R12 遗漏，默认会适用 PUBLIC）
CREATE POLICY stl_update ON public.stock_transfer_lines FOR UPDATE TO cp_app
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
-- transfer_id 不可变由 fn_check_stl_immutable BEFORE INSERT OR UPDATE 触发器保证(见下)
-- RLS 只负责项目范围, 字段不变性由触发器负责

-- R12-I01: 新增触发器保护 transfer_id / tenant_id 不可变(真正的数据库层保护)
-- R14-I02 增强：R13 版只保护 transfer_id/tenant_id，无法阻止已执行明细被改
-- R15-I03 更正（Round 14 "pending→executed 已完整冻结"结论被独立审查证伪）：
--   R14 允许 pending→executed 与 quantity/batch/material 同语句修改，且 executed 只冻结五列，
--   未要求存在 completed execution + out/in 流水，导致"明细已 executed 但库存事实不存在"。
-- R15 规则（唯一合法时序：pending 完成最终确认 → 生成执行记录/两条流水 → 执行记录 completed
--   → 明细单独 UPDATE 置 executed；详见 §6.6.4 R15-I03 专节与延迟触发器）：
--   1) INSERT 必须 status='pending'；禁止直插 executed/cancelled；
--   2) 全状态不可变：tenant_id、transfer_id、idempotency_key；
--   3) pending 非状态迁移：允许在授权内修改 source_batch_id/target_batch_id/material_id/
--      quantity/unit_cost/source_line_id/line_no（最终确认阶段）；
--   4) 状态迁移只允许 pending→executed、pending→cancelled 两条单向；
--   5) 状态迁移语句本身不得同时修改任何业务事实字段（防止"改数量的同时置 executed"绕过冻结）；
--   6) executed/cancelled 为终态：整行业务字段冻结，任何 UPDATE 拒绝；
--   7) 明细置 executed 后是否真的存在 completed execution + 一出一入流水，由提交边界的
--      DEFERRABLE 触发器 fn_check_stl_execution_consistency 与 T7 共同核验（见 §6.6.5）。
CREATE OR REPLACE FUNCTION fn_check_stl_immutable() RETURNS trigger AS $$
DECLARE
  v_tr_status varchar;
BEGIN
  -- (0) INSERT：明细必须从 pending 起步，且只能在表头 draft 阶段新增
  IF TG_OP = 'INSERT' THEN
    IF NEW.status IS DISTINCT FROM 'pending' THEN
      RAISE EXCEPTION 'stock_transfer_lines INSERT 必须以 pending 起步，禁止直接创建 % 明细(R15-I03)', NEW.status;
    END IF;
    -- R15-I03 复核新增：审批后新增明细会绕过审批范围，fail-closed 仅允许 draft 新增
    SELECT t.status INTO v_tr_status
      FROM public.stock_transfers t
     WHERE t.tenant_id = NEW.tenant_id AND t.id = NEW.transfer_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION '明细引用的调拨单不存在或跨租户(R15-I03)';
    END IF;
    IF v_tr_status <> 'draft' THEN
      RAISE EXCEPTION '调拨明细只能在调拨单 draft 状态新增（当前 %）(R15-I03)', v_tr_status;
    END IF;
    RETURN NEW;
  END IF;

  -- (1) 全状态不可变列
  IF NEW.transfer_id IS DISTINCT FROM OLD.transfer_id THEN
    RAISE EXCEPTION 'stock_transfer_lines.transfer_id 不可修改(R12-I01: 禁止明细换绑其他调拨单)';
  END IF;
  IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
    RAISE EXCEPTION 'stock_transfer_lines.tenant_id 不可修改(R12-I01/R14-I02)';
  END IF;
  IF NEW.idempotency_key IS DISTINCT FROM OLD.idempotency_key THEN
    RAISE EXCEPTION 'stock_transfer_lines.idempotency_key 不可修改(R14-I02: 防止幂等关联失效)';
  END IF;

  -- (2) executed / cancelled 终态：整行业务字段冻结
  IF OLD.status IN ('executed', 'cancelled') THEN
    IF NEW.source_batch_id IS DISTINCT FROM OLD.source_batch_id
       OR NEW.target_batch_id IS DISTINCT FROM OLD.target_batch_id
       OR NEW.material_id     IS DISTINCT FROM OLD.material_id
       OR NEW.quantity        IS DISTINCT FROM OLD.quantity
       OR NEW.unit_cost       IS DISTINCT FROM OLD.unit_cost
       OR NEW.source_line_id  IS DISTINCT FROM OLD.source_line_id
       OR NEW.line_no         IS DISTINCT FROM OLD.line_no
       OR NEW.status          IS DISTINCT FROM OLD.status THEN
      RAISE EXCEPTION '% 明细整行业务字段冻结，禁止任何修改(R15-I03)', OLD.status;
    END IF;
    RETURN NEW;
  END IF;

  -- (3) status 迁移 + 状态迁移语句的业务字段冻结
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NOT (OLD.status = 'pending' AND NEW.status IN ('executed', 'cancelled')) THEN
      RAISE EXCEPTION '明细状态只允许 pending→executed / pending→cancelled，禁止 %→%(R14-I02)',
        OLD.status, NEW.status;
    END IF;

    -- R15-I03：状态迁移语句不得同时改写业务事实字段
    IF NEW.source_batch_id IS DISTINCT FROM OLD.source_batch_id
       OR NEW.target_batch_id IS DISTINCT FROM OLD.target_batch_id
       OR NEW.material_id     IS DISTINCT FROM OLD.material_id
       OR NEW.quantity        IS DISTINCT FROM OLD.quantity
       OR NEW.unit_cost       IS DISTINCT FROM OLD.unit_cost
       OR NEW.source_line_id  IS DISTINCT FROM OLD.source_line_id
       OR NEW.line_no         IS DISTINCT FROM OLD.line_no THEN
      RAISE EXCEPTION '状态迁移语句不得同时修改批次/物料/数量/成本/行号；请先在 pending 状态完成最终确认(R15-I03)';
    END IF;
  END IF;

  -- (4) pending 非状态迁移：业务字段可在 RLS/应用授权内修改，不额外拦截
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stl_immutable
  BEFORE INSERT OR UPDATE ON public.stock_transfer_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_stl_immutable();

-- 角色授权(R12-I01 补充: cp_app 才能 UPDATE, cp_worker/audit_ro 不能)
-- R13-I01：补 PUBLIC 回收（默认 PUBLIC 无表级权限，但显式 REVOKE 防止历史 GRANT 残留）
REVOKE ALL ON public.stock_transfer_lines FROM PUBLIC;
REVOKE ALL ON public.stock_transfer_lines FROM cp_worker;
REVOKE ALL ON public.stock_transfer_lines FROM cp_audit_ro;
GRANT UPDATE ON public.stock_transfer_lines TO cp_app;
GRANT SELECT ON public.stock_transfer_lines TO cp_app, cp_audit_ro;
GRANT INSERT ON public.stock_transfer_lines TO cp_app;
-- 不授予 DELETE：无 RLS delete policy + 无 GRANT DELETE 双重默认拒绝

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

-- R13-I01：SELECT 显式 TO cp_app, cp_audit_ro
CREATE POLICY ste_select ON public.stock_transfer_executions FOR SELECT TO cp_app, cp_audit_ro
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

-- R13-I01：INSERT 显式 TO cp_app
CREATE POLICY ste_insert ON public.stock_transfer_executions FOR INSERT TO cp_app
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

**R14-I01 / R15-I02：RLS 递归消除（受控 SECURITY DEFINER 辅助函数，不删除策略、不放松不变量）**

递归机理（R14 复核确认）：PostgreSQL 对一条 RLS policy USING 表达式内引用的、同样启用了 RLS 的表，会叠加该表的 policy 再做一次行级过滤。R13 的 `stock_transfers_delete` 内联子查询访问 `stock_transfer_executions` → 触发 `ste_select`；而 `ste_select` 的 USING 又子查询回 `stock_transfers` → 再次触发 `stock_transfers` 的 policy 集合（含 delete 所在表的策略求值）→ 两表 policy 相互引用形成无限递归，DELETE 在策略展开阶段即报错，无法执行。单向引用（lines/executions 的 policy 引用 transfers，而 transfers 的 policy 不回引 lines/executions）不构成递归，递归仅存在于 delete↔ste_select 这一环。

修复思路：把"该调拨是否存在 completed execution"这一**结构化存在性判断**收敛进一个以表 owner 身份运行、内部绕过 RLS 但不依赖调用者身份做授权的辅助函数；DELETE policy 只调用函数，不再在 policy 表达式里内联引用 executions 表，递归链被物理切断。业务授权（租户、项目范围、角色）仍完整保留在 policy 的其余 USING 条件与表级 GRANT 中。

```sql
-- 辅助函数：判断某租户下某调拨是否存在 completed execution。
-- R15-I02 更正：R14 版本只按入参 tenant_id/transfer_id 查询，cp_app 可直接传入任意租户/调拨 ID，
--   通过布尔返回值探测"其他租户/无权项目是否存在 completed execution"。只返回 boolean
--   不等于没有信息泄露。R15 在函数内部强制执行调用者上下文校验。
-- R16-I01 再更正：调用者上下文不再来自可伪造的 app.* GUC，而是来自
--   security.app_contexts 的 token 登记行（backend_pid + xact_id + session_user + TTL 校验）。
--   校验链：
--   ① 调用者当前租户（fn_current_tenant_id）必须存在且等于 p_tenant_id；
--   ② 调拨单必须存在，且调用者是该调拨的参与方（source/target 在 fn_current_project_scope）
--      或数据面公司管理员（fn_is_company_admin，来自已验证登记的 role_scope）；
--   ③ 只有通过 ①② 才返回真实 EXISTS；校验失败一律返回 TRUE（fail-closed 哨兵：
--      "无法证明不存在 completed execution"）。这样 DELETE policy 的 NOT fn(...) 恒为假，
--      删除被拒；直接调用也无法区分"真有 completed"与"无权"，杜绝跨租户/跨项目探测。
--   ④ 函数仍只返回 boolean，不返回行/列；owner=cp_migration、BYPASSRLS 仅用于绕过
--      stock_transfers/stock_transfer_executions 的 RLS 以避免 delete↔ste_select 递归，
--      不授予 cp_app 任何 BYPASSRLS，也不是通用 RLS 绕过通道。
-- 上下文来源与生命周期：
--   服务端在同一事务内调用 fn_context_open 取得 token，set_config('app.context_token', ..., true)；
--   提交后 xact_id 变化自动失效；回滚撤销登记行；连接池换事务/换连接无法复用；
--   缺失/过期/伪造 token → fn_current_* 为 NULL/false → 返回 TRUE。
--   直接 SET app.tenant_id/app.project_scope/app.role_scope 不影响本函数。
-- 调用路径一致性：
--   直接 SQL 调用与 stock_transfers_delete policy 内部调用执行同一函数体、同一已验证上下文，
--   安全约束完全相同；policy 外层仍有 tenant + 项目 OR + status 条件，函数内部再校验一次，
--   两层都不会因为函数返回 TRUE 而放行删除。
CREATE OR REPLACE FUNCTION public.fn_transfer_has_completed_execution(
    p_tenant_id uuid,
    p_transfer_id uuid
) RETURNS boolean
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_tenant  uuid;
  v_scope   uuid[];
  v_admin   boolean;
  v_src     uuid;
  v_tgt     uuid;
BEGIN
  -- ① 调用者租户上下文必须存在且与入参一致
  v_tenant := public.fn_current_tenant_id();
  IF v_tenant IS NULL OR p_tenant_id IS NULL OR v_tenant <> p_tenant_id THEN
    RETURN TRUE;  -- fail-closed：无权判定
  END IF;

  v_scope := public.fn_current_project_scope();
  v_admin := COALESCE(public.fn_is_company_admin(), false);

  -- ② 调拨单必须存在且调用者是参与方
  SELECT t.source_project_id, t.target_project_id
    INTO v_src, v_tgt
    FROM public.stock_transfers t
   WHERE t.tenant_id = p_tenant_id AND t.id = p_transfer_id;
  IF NOT FOUND THEN
    RETURN TRUE;  -- 不存在/跨租户：同样 fail-closed，不区分
  END IF;

  IF NOT (v_admin
          OR COALESCE(v_src = ANY(v_scope), false)
          OR COALESCE(v_tgt = ANY(v_scope), false)) THEN
    RETURN TRUE;  -- 无权项目：fail-closed
  END IF;

  -- ③ 授权通过后才返回真实事实
  RETURN EXISTS (
    SELECT 1
      FROM public.stock_transfer_executions e
     WHERE e.tenant_id   = p_tenant_id
       AND e.transfer_id = p_transfer_id
       AND e.status      = 'completed'
  );
END;
$$;

ALTER FUNCTION public.fn_transfer_has_completed_execution(uuid, uuid) OWNER TO cp_migration;
REVOKE ALL ON FUNCTION public.fn_transfer_has_completed_execution(uuid, uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.fn_transfer_has_completed_execution(uuid, uuid) FROM cp_worker, cp_audit_ro, cp_admin;
GRANT EXECUTE ON FUNCTION public.fn_transfer_has_completed_execution(uuid, uuid) TO cp_app;
-- 仅 cp_app EXECUTE；cp_worker / cp_audit_ro / cp_admin / PUBLIC 均不可调用。
-- 表级 DELETE 仍只授予 cp_app；cp_admin 即使 BYPASSRLS 也无表级 DML 与函数 EXECUTE。
```

> 为什么不用 SECURITY INVOKER：INVOKER 函数内查询仍以 cp_app 身份叠加 executions 的 RLS，递归依旧存在。DEFINER 是切断"policy 表达式内 RLS 再展开"的标准手段；R15 通过"调用者租户一致性 + 项目参与方校验 + 无权返回 fail-closed TRUE + 只返回布尔 + 最小 EXECUTE 授权"把它收敛为单一用途函数，而不是通用 RLS 绕过通道。函数的 BYPASSRLS 来自 owner `cp_migration`，不改变 cp_app 的角色属性。
>
> 公司管理员的两条路径必须区分：应用层公司管理员使用 `cp_app` 连接，并持有 `fn_context_open(..., role_scope='company_admin')` 签发的已验证 token（函数放行，按 tenant 边界判定）；数据库角色 `cp_admin` 不参与业务 DML、无 EXECUTE，二者不得混用。PD-11（跨项目调拨审批层级）仍 OPEN，本函数只回答"是否存在 completed execution"，不判断审批权限。

修复后 DELETE 的两层判定（不变量一条不少）：
1. 对象层：cp_app 持 `GRANT DELETE ON stock_transfers`，cp_worker/cp_audit_ro/cp_admin/PUBLIC 无 DELETE（GRANT/REVOKE 矩阵不变）。
2. RLS 层 `stock_transfers_delete`：`tenant_id = fn_current_tenant_id()`（跨租户拒绝）AND（公司管理员 OR 来源项目成员 OR 目标项目成员，无关项目成员拒绝）AND `status IN ('draft','cancelled')`（已执行/审批中状态拒绝，且状态篡改由 R14-I02 的 transfers 字段冻结触发器拦截）AND `NOT fn_transfer_has_completed_execution(...)`（有 completed execution 拒绝）。**R15-I02**：函数内部再次校验"调用者租户 = p_tenant_id"且"调用者为该调拨参与方或公司管理员"，任一不满足返回 TRUE（fail-closed），使 `NOT fn(...)` 为假，删除被拒；因此即使 policy 的 OR 条件或调用方式变化，也不会因函数返回 FALSE 而误放行。

R14 对三表全部 10 条 policy 的递归复核结论：

| # | Policy | 表 | 命令 | TO | 引用关系 | R14 递归结论 |
|---|---|---|---|---|---|---|
| 1 | stock_transfers_select | transfers | SELECT | cp_app, cp_audit_ro | 仅已验证上下文辅助函数，无表子查询 | 无递归，保留 |
| 2 | stock_transfers_insert | transfers | INSERT | cp_app | 仅已验证上下文辅助函数 | 无递归，保留 |
| 3 | stock_transfers_update | transfers | UPDATE | cp_app | 仅已验证上下文辅助函数 | 无递归，保留；**R15-I01**：WITH CHECK 的 OR 不证明双端授权，端点变更由 `fn_check_transfer_header_freeze` 独立判定 |
| 4 | stock_transfers_delete | transfers | DELETE | cp_app | 改为 DEFINER 布尔函数 | **R14 已切断递归**；**R15-I02** 函数内增加调用者租户/项目范围校验，无权返回 fail-closed TRUE |
| 5 | stl_select | lines | SELECT | cp_app, cp_audit_ro | 单向引用 transfers | 单向，无环，保留 |
| 6 | stl_insert | lines | INSERT | cp_app | 单向引用 transfers | 单向，无环，保留 |
| 7 | stl_update | lines | UPDATE | cp_app | 单向引用 transfers | 单向，无环，保留（字段冻结见 R14-I02） |
| 8 | ste_select | executions | SELECT | cp_app, cp_audit_ro | 单向引用 transfers | 单向，无环，保留（递归对端已消除，不再回环） |
| 9 | ste_insert | executions | INSERT | cp_app | 单向引用 transfers | 单向，无环，保留（非法 INSERT 状态见 R14-I02） |
| 10 | ste_update | executions | UPDATE | cp_app | 单向引用 transfers | 单向，无环，保留 |

失败关闭与边界：
- 缺失/无效/过期/伪造上下文 token：`fn_current_tenant_id()` 返回 NULL → 所有 USING 不匹配，SELECT 返回 0 行、INSERT WITH CHECK 拒绝；空项目范围（非管理员）仅可见无项目关联记录（调拨场景为 0 行）。直接设置 `app.tenant_id/app.project_scope` 不影响判定。
- 无关项目成员：source/target 均不在 scope 且非管理员 → 不可见；跨租户：tenant_id 不匹配 → 拒绝。
- 全部为 PERMISSIVE 策略，项目条件用 AND/OR 限定在同一 USING 内，不新增会放宽租户边界的独立 PERMISSIVE 策略；租户隔离（tenant_id=...）作为必要 AND 条件，不会被项目 OR 放宽。

**R13-I01：调拨三表 GRANT/REVOKE 全量核对矩阵（六角色 × 四命令，含继承与 owner）**

对象权限（DAC/GRANT）与行级安全（RLS policy）是两层独立控制，必须同时通过。下表为**对象权限层**事实：

| 表 | 角色 | SELECT | INSERT | UPDATE | DELETE | 依据 |
|---|---|---|---|---|---|---|
| stock_transfers | PUBLIC | 否 | 否 | 否 | 否 | `REVOKE ALL ... FROM PUBLIC`（R13 补） |
| stock_transfers | cp_app | 是 | 是 | 是 | 是（受 delete policy 收敛） | R13 补 GRANT 块；DELETE 仅 draft/cancelled 且无 completed execution 时 RLS 放行 |
| stock_transfers | cp_worker | 否 | 否 | 否 | 否 | `REVOKE ALL ... FROM cp_worker` |
| stock_transfers | cp_audit_ro | 是 | 否 | 否 | 否 | 仅 `GRANT SELECT`；无 BYPASSRLS；SELECT 受 RLS 行过滤；不产生写权限 |
| stock_transfers | cp_migration | 是（owner 隐式） | 是 | 是 | 是 | 表 owner，持有全部表级权限且 BYPASSRLS，仅限迁移/维护窗口 |
| stock_transfers | cp_admin | 否（无直接 GRANT） | 否 | 否 | 否 | 设计不向 cp_admin 授业务表 DML；其 BYPASSRLS 不绕过缺失的对象权限 |
| stock_transfer_lines | PUBLIC | 否 | 否 | 否 | 否 | R13 补 `REVOKE ALL ... FROM PUBLIC` |
| stock_transfer_lines | cp_app | 是 | 是 | 是 | 否 | 显式 GRANT SELECT/INSERT/UPDATE；无 DELETE GRANT 且无 delete policy |
| stock_transfer_lines | cp_worker | 否 | 否 | 否 | 否 | `REVOKE ALL ... FROM cp_worker` |
| stock_transfer_lines | cp_audit_ro | 是 | 否 | 否 | 否 | 仅 SELECT |
| stock_transfer_lines | cp_migration | 是（owner） | 是 | 是 | 是 | owner 隐式全权限 + BYPASSRLS，维护窗口 |
| stock_transfer_lines | cp_admin | 否 | 否 | 否 | 否 | 无直接 GRANT |
| stock_transfer_executions | PUBLIC | 否 | 否 | 否 | 否 | R12 已有 `REVOKE ALL ... FROM PUBLIC` |
| stock_transfer_executions | cp_app | 是 | 是 | 是（受限） | 否 | GRANT SELECT,INSERT,UPDATE；update policy 仅放行 pending 行；无 DELETE |
| stock_transfer_executions | cp_worker | 否 | 否 | 否 | 否 | `REVOKE ALL ... FROM cp_worker` |
| stock_transfer_executions | cp_audit_ro | 是 | 否 | 否 | 否 | 仅 SELECT |
| stock_transfer_executions | cp_migration | 是（owner） | 是 | 是 | 是 | owner 隐式 + BYPASSRLS，维护窗口 |
| stock_transfer_executions | cp_admin | 否 | 否 | 否 | 否 | 无直接 GRANT |

继承与边界说明：
- 角色继承前提：实施时 `GRANT cp_app TO cp_worker` 之类的成员关系**不得创建**。cp_worker 与 cp_app 是平级独立角色；若实施期误建成员关系，cp_worker 将继承 cp_app 的全部调拨写权限，本矩阵失效——列为实施验收项（真实库 NOT TESTED）。
- PUBLIC：PostgreSQL 新建表默认对 PUBLIC 无表级 DML 权限（仅 CONNECT/TEMP 在库级），但三表均显式 `REVOKE ALL FROM PUBLIC`，防止模板或历史授权残留。
- cp_audit_ro：无 BYPASSRLS（AUDIT-D1 方案 A）；SELECT 受 RLS 行过滤；对象层只有 SELECT，任何写命令在权限检查阶段即被拒绝。
- cp_migration：表 owner，FORCE ROW LEVEL SECURITY 对 owner 仍受 RLS 约束，但 owner 同时被授予 BYPASSRLS（见 §5.1），故实际可绕过；仅维护窗口使用，迁移脚本不写业务数据。
- cp_admin：BYPASSRLS 属性不等于对象权限；未 GRANT 即不能 DML。
- TRUNCATE/REFERENCES/TRIGGER：三表均未授予任何运行角色；owner 隐式持有，限维护窗口。
- 表 owner 统一为 cp_migration（实施验收项，NOT TESTED）。

**R13-I01：SECURITY INVOKER 触发器与 RLS 可见性核验（跨项目调拨专项）**

事实基线（逐条 grep 核验）：
1. 当前设计文档中 `ENABLE ROW LEVEL SECURITY` 的业务表只有 users 与调拨三表；`stock_moves`、`stock_batches` **没有任何 RLS POLICY**（仅有 §5.2.1 表类型策略表的分类声明，不等于已启用 RLS）。
2. `fn_check_move_project()`、`fn_check_execution_completion()`、`fn_check_transfer_pair_complete()` 均未声明 SECURITY DEFINER，即默认 **SECURITY INVOKER**，触发器函数内对其他表的查询以触发语句的调用者（cp_app）权限与 RLS 上下文执行。
3. 三个上下文辅助函数（fn_current_tenant_id 等）是 SECURITY DEFINER，但只读 `security.app_contexts` 的已验证登记行、不查业务表，不构成可见性放大。

触发器内逐查询的 RLS 过滤分析（调用者 = cp_app）：

| 触发器内查询的表 | 是否启用 RLS | 是否被调用者 RLS 过滤 | 跨项目调拨下的可见性结论 |
|---|---|---|---|
| stock_transfer_executions（fn_check_move_project 取 ex_status/ex_line/tr_id） | 是 | 是，受 ste_select 过滤 | ste_select 的 OR 条件：source 或 target 项目在 scope 即可见。执行者对任一参与项目有 scope 即可见该 execution |
| stock_transfer_lines（取物料/数量/批次） | 是 | 是，受 stl_select 过滤 | 同上，经 transfer 的 OR 项目范围，单侧项目成员可见 |
| stock_transfers（取状态/仓库/项目） | 是 | 是，受 stock_transfers_select 过滤 | 同上 |
| stock_batches（取批次项目/仓库，来源批次与目标批次各查一次） | **否（当前无 POLICY）** | 否 | cp_app 持有表级 SELECT 即可见同租户全部批次，跨项目查询不会 NOT FOUND |
| stock_moves（T7/pair 触发器 count/sum 流水） | **否（当前无 POLICY）** | 否 | 延迟触发器可统计该 execution 的全部 out/in 流水，不存在"只看到部分流水" |

跨项目调拨四种成员形态的结论（基于当前设计）：

| 执行者 scope | 能否完成执行事务 | 依据 |
|---|---|---|
| 仅来源项目成员 | 能 | 三调拨表 policy 为 source OR target 单侧命中；批次/流水表无 RLS，目标批次查询不受限 |
| 仅目标项目成员 | 能 | 同上，OR 条件另一侧命中 |
| 同时属于两个项目 | 能 | 两侧均命中 |
| 两个项目均不在 scope（同租户） | 不能 | 三表 policy 全部不匹配，execution INSERT 的 WITH CHECK 即拒绝，事务在第一条写入失败 |
| 跨租户 | 不能 | 所有 policy 的 tenant_id 必要 AND 条件不匹配；触发器内查询也带 tenant_id 谓词 |

识别出的设计缺口（HOLD，不在本轮擅自扩大权限或改安全模型）：
- **缺口 G1**：stock_moves、stock_batches 当前无 RLS POLICY。项目级 IMMUTABLE_FACT/PROJECT_LEVEL 表长期裸奔依赖 cp_app 表级 SELECT，同租户内应用后端可读取任意项目批次与流水（应用层 API 授权之外无数据库第二道防线）。是否在 P0-B 实施期为这两张表补 RLS，属于实施范围决策，立 **PD-15 OPEN**（历史记录；2026-12-07 技术决定为启用项目级 RLS，项目负责人签署待定，详见主决策文件第 4 节）。
- **缺口 G2（条件性风险）**：若未来给 stock_moves 启用项目级 RLS（按 NEW.project_id 单项目 USING），则跨项目调拨事务中：transfer_out 行的触发器去 count transfer_in 流水时，调用者若仅持来源项目 scope，将看不到 target 项目的 in 流水 → count 恒为 0 → 合法调拨被误拒。同理 fn_check_move_project 查目标批次可能 NOT FOUND。
- **安全的数据库层解决方案（不扩大普通用户权限，作为 PD-15 的预选方案记录）**：将不变量校验触发器函数改造为受控 SECURITY DEFINER——
  1. 函数 owner = cp_migration（BYPASSRLS），`SET search_path = public`，`REVOKE ALL ON FUNCTION ... FROM PUBLIC`，仅由触发器调用（不授予 EXECUTE 给业务角色也可，触发器以 owner 身份执行）；
  2. 函数内**不使用**调用者上下文做放行判断，只做结构化不变量校验（项目链闭环、一出一入、数量一致、租户一致），所有查询仍带 `tenant_id = NEW.tenant_id` 谓词，租户边界不放松；
  3. 业务"谁能执行调拨"的授权仍由 cp_app 上下文下的 RLS policy 在 INSERT/UPDATE 入口把关，DEFINER 函数不承担授权判断，只保证可见性不影响不变量校验；
  4. 普通角色（cp_app/cp_worker）不新增任何表级权限，不满足"扩大普通用户权限"的反模式。
- 当前状态：在 G1 落地前，现有 SECURITY INVOKER 触发器对跨项目调拨**可正常工作**（证据：被查询的批次/流水表无 RLS，调拨三表 OR 策略单侧命中）；G2 仅在 G1 实施时触发，故本项标记 **DESIGN_REVISED（分析与预案完成）+ NOT TESTED（真实 PostgreSQL 行为未执行）**，不宣称数据库实测 PASS。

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

-- R15-I03：同一调拨明细至多一条 completed execution（并发执行的数据库级唯一防线）
-- 局部唯一索引在 status 从 pending 更新为 completed 时生效；第二个并发事务命中 23505，
-- 整笔事务回滚（不得吞掉异常后继续提交部分流水）。pending/cancelled execution 不在此索引内。
CREATE UNIQUE INDEX uq_ste_completed_per_line
  ON public.stock_transfer_executions (tenant_id, transfer_line_id)
  WHERE status = 'completed';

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
  ln_status        varchar;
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

  -- 执行记录存在且同租户
  -- R15-I03：调拨流水只允许在执行记录 status='pending' 时写入（强制唯一合法时序：
  --   pending execution → out/in 流水 → execution completed → 明细 executed）；
  --   completed/cancelled 后追加流水一律拒绝，避免"已执行后补流水"。
  SELECT status, transfer_line_id INTO ex_status, ex_line
    FROM public.stock_transfer_executions WHERE id = NEW.transfer_execution_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨执行记录不存在或跨租户'; END IF;
  IF ex_status <> 'pending' THEN
    RAISE EXCEPTION '调拨流水只能在执行记录 pending 状态写入（当前 %）(R15-I03)', ex_status;
  END IF;

  -- 调拨明细（经执行记录引用；数量/物料权威来源是明细）
  -- R15-I03：明细必须仍为 pending；executed/cancelled 明细禁止再产生流水
  SELECT material_id, quantity, source_batch_id, target_batch_id, status
    INTO ln_material, ln_qty, ln_src_batch, ln_tgt_batch, ln_status
    FROM public.stock_transfer_lines
   WHERE id = ex_line AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨明细不存在'; END IF;
  IF ln_status <> 'pending' THEN
    RAISE EXCEPTION '调拨流水只能针对 pending 明细写入（当前 %）(R15-I03)', ln_status;
  END IF;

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
-- R14-I02 修复：
--   ① R13 版用 OLD.status 判状态转换，但触发器同时注册 BEFORE INSERT OR UPDATE，
--      INSERT 时 OLD 为 NULL，OLD.status 求值为 NULL → 全部状态分支被绕过，
--      可直接 INSERT 一条 status='completed' 的执行记录（非法终态直插）。R14 显式分 TG_OP。
--   ② 关键字段不可变原仅在 UPDATE 分支；R14 明确 INSERT 必须从 pending 起步，
--      且 tenant_id/transfer_id/transfer_line_id/idempotency_key 在 INSERT 即须非空合法，
--      UPDATE 时四列（含 tenant_id）一律不可变。
CREATE OR REPLACE FUNCTION fn_check_execution_status() RETURNS trigger AS $$
DECLARE
  v_line_status varchar;
  v_tr_status   varchar;
  v_tr_src_proj uuid;
  v_tr_tgt_proj uuid;
BEGIN
  IF TG_OP = 'INSERT' THEN
    -- R14-I02：禁止直接 INSERT completed/cancelled，执行记录必须从 pending 开始，
    -- 再在同一执行事务内经 ste_update（pending→completed/cancelled）流转；
    -- 终态由 T7 延迟约束触发器 fn_check_execution_completion 在提交时校验配对流水。
    IF NEW.status IS DISTINCT FROM 'pending' THEN
      RAISE EXCEPTION '执行记录 INSERT 必须以 pending 起步，禁止直接创建 % 记录(R14-I02)', NEW.status;
    END IF;
    -- INSERT 即要求关键关联列非空（防止空壳执行记录绕过关联）
    IF NEW.tenant_id IS NULL OR NEW.transfer_id IS NULL
       OR NEW.transfer_line_id IS NULL OR NEW.idempotency_key IS NULL THEN
      RAISE EXCEPTION '执行记录 INSERT 时 tenant_id/transfer_id/transfer_line_id/idempotency_key 必须非空(R14-I02)';
    END IF;
    -- R15-I03：执行记录只能针对 pending 明细，且调拨单必须 approved
    SELECT l.status, t.status, t.source_project_id, t.target_project_id
      INTO v_line_status, v_tr_status, v_tr_src_proj, v_tr_tgt_proj
      FROM public.stock_transfer_lines l
      JOIN public.stock_transfers t
        ON t.tenant_id = l.tenant_id AND t.id = l.transfer_id
     WHERE l.tenant_id = NEW.tenant_id
       AND l.id = NEW.transfer_line_id
       AND l.transfer_id = NEW.transfer_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION '执行记录引用的调拨明细不存在或不属于该调拨单(R15-I03)';
    END IF;
    IF v_line_status <> 'pending' THEN
      RAISE EXCEPTION '执行记录只能针对 pending 明细创建（当前明细 %）(R15-I03)', v_line_status;
    END IF;
    IF v_tr_status <> 'approved' THEN
      RAISE EXCEPTION '执行记录只能在调拨单 approved 状态创建（当前调拨单 %）(R15-I03)', v_tr_status;
    END IF;
    -- R15-I01/R15-I03 复核新增：跨项目调拨的"最终库存变更"要求双端授权，
    -- 防止单侧成员发起→自行审批→自行执行，绕开目标项目。审批层级本身仍 PD-11 OPEN；
    -- 单侧成员仍可发起（INSERT）与查看，但不能独立执行跨项目调拨。
    IF v_tr_src_proj IS DISTINCT FROM v_tr_tgt_proj THEN
      IF NOT (COALESCE(public.fn_is_company_admin(), false)
              OR (COALESCE(v_tr_src_proj = ANY(public.fn_current_project_scope()), false)
                  AND COALESCE(v_tr_tgt_proj = ANY(public.fn_current_project_scope()), false))) THEN
        RAISE EXCEPTION '跨项目调拨执行要求调用者同时具备来源与目标项目管理范围（或公司管理员）(R15-I03)';
      END IF;
    END IF;
    RETURN NEW;
  END IF;

  -- TG_OP = 'UPDATE'
  -- pending/completed/cancelled 的状态迁移规则
  IF OLD.status = 'completed' OR OLD.status = 'cancelled' THEN
    IF NEW.status IS DISTINCT FROM OLD.status THEN
      RAISE EXCEPTION '已完成/已取消的执行记录禁止变更状态';
    END IF;
  END IF;
  IF NEW.status = 'completed' AND OLD.status <> 'pending' THEN
    RAISE EXCEPTION '执行记录只能从 pending 转为 completed';
  END IF;
  IF NEW.status = 'cancelled' AND OLD.status <> 'pending' THEN
    RAISE EXCEPTION '执行记录只能从 pending 转为 cancelled';
  END IF;
  -- R14-I02：关键字段不可变（补 tenant_id；四列在任何 UPDATE 下均不得改变，
  -- 防止通过改租户/换绑调拨单/换明细/换幂等键使既有 stock_moves 关联失效）
  IF NEW.idempotency_key  IS DISTINCT FROM OLD.idempotency_key
     OR NEW.transfer_id      IS DISTINCT FROM OLD.transfer_id
     OR NEW.transfer_line_id IS DISTINCT FROM OLD.transfer_line_id
     OR NEW.tenant_id        IS DISTINCT FROM OLD.tenant_id THEN
    RAISE EXCEPTION '执行记录 tenant_id/transfer_id/transfer_line_id/idempotency_key 禁止修改(R14-I02)';
  END IF;
  -- R14-I02：completed/cancelled 终态行除上述状态与关联列外，亦不得借 UPDATE 改任何业务字段。
  -- 正常执行事务只会在 pending 行上把 status 置为 completed/cancelled（并写 executed_at 等），
  -- 终态之后的任何 UPDATE 在此拦截（状态已不可变，此处再封 executed_at/error 等残余字段改写）。
  IF OLD.status IN ('completed', 'cancelled')
     AND NEW IS DISTINCT FROM OLD THEN
    RAISE EXCEPTION '终态执行记录(%)整行冻结，禁止任何 UPDATE(R14-I02)', OLD.status;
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
  cur_status      varchar;
  v_line_id       uuid;
  out_cnt         int;
  in_cnt          int;
  out_qty         numeric;
  in_qty          numeric;
  v_line_status   varchar;
  v_line_src      uuid;
  v_line_tgt      uuid;
  v_line_mat      uuid;
  v_line_qty      numeric;
  v_tr_src_proj   uuid;
  v_tr_tgt_proj   uuid;
  v_out_batch     uuid;
  v_out_mat       uuid;
  v_out_proj      uuid;
  v_out_qty_one   numeric;
  v_in_batch      uuid;
  v_in_mat        uuid;
  v_in_proj       uuid;
  v_in_qty_one    numeric;
BEGIN
  -- 延迟触发器在提交时执行，必须重新查询当前持久化状态（R11 修复的核心）
  -- INSERT 事件看到的 NEW 是插入时的镜像，事务内可能已 UPDATE 成其他状态
  SELECT status, transfer_line_id INTO cur_status, v_line_id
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

    -- R15-I03：completed 执行记录必须绑定一条已 executed 的明细，且流水最终字段与明细一致。
    -- 这样即使明细在流水写入后被改（同事务），提交边界仍会拒绝，杜绝"流水与明细事实脱节"。
    IF v_line_id IS NULL THEN
      RAISE EXCEPTION 'completed 执行记录必须引用调拨明细(R15-I03)';
    END IF;

    SELECT l.status, l.source_batch_id, l.target_batch_id, l.material_id, l.quantity,
           t.source_project_id, t.target_project_id
      INTO v_line_status, v_line_src, v_line_tgt, v_line_mat, v_line_qty,
           v_tr_src_proj, v_tr_tgt_proj
      FROM public.stock_transfer_lines l
      JOIN public.stock_transfers t
        ON t.tenant_id = l.tenant_id AND t.id = l.transfer_id
     WHERE l.tenant_id = NEW.tenant_id AND l.id = v_line_id;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'completed 执行记录引用的明细/调拨单不存在(R15-I03)';
    END IF;
    IF v_line_status <> 'executed' THEN
      RAISE EXCEPTION 'completed 执行记录对应的明细必须已 executed（当前 %）(R15-I03)', v_line_status;
    END IF;
    IF v_line_tgt IS NULL THEN
      RAISE EXCEPTION 'executed 明细的 target_batch_id 必须非空(R15-I03)';
    END IF;

    SELECT m.batch_id, m.material_id, m.project_id, m.quantity
      INTO v_out_batch, v_out_mat, v_out_proj, v_out_qty_one
      FROM public.stock_moves m
     WHERE m.tenant_id = NEW.tenant_id AND m.transfer_execution_id = NEW.id
       AND m.transfer_line_key = 'out';
    IF NOT FOUND THEN
      RAISE EXCEPTION 'completed 执行记录缺少 out 流水(R15-I03)';
    END IF;

    SELECT m.batch_id, m.material_id, m.project_id, m.quantity
      INTO v_in_batch, v_in_mat, v_in_proj, v_in_qty_one
      FROM public.stock_moves m
     WHERE m.tenant_id = NEW.tenant_id AND m.transfer_execution_id = NEW.id
       AND m.transfer_line_key = 'in';
    IF NOT FOUND THEN
      RAISE EXCEPTION 'completed 执行记录缺少 in 流水(R15-I03)';
    END IF;

    IF v_out_batch <> v_line_src OR v_in_batch <> v_line_tgt THEN
      RAISE EXCEPTION 'out/in 流水批次必须分别等于明细来源/目标批次(R15-I03)';
    END IF;
    IF v_out_mat <> v_line_mat OR v_in_mat <> v_line_mat THEN
      RAISE EXCEPTION 'out/in 流水物料必须等于明细物料(R15-I03)';
    END IF;
    IF v_out_qty_one <> v_line_qty OR v_in_qty_one <> v_line_qty THEN
      RAISE EXCEPTION 'out/in 流水数量必须等于明细 quantity（明细=%, out=%, in=%）(R15-I03)',
        v_line_qty, v_out_qty_one, v_in_qty_one;
    END IF;
    IF v_out_proj <> v_tr_src_proj OR v_in_proj <> v_tr_tgt_proj THEN
      RAISE EXCEPTION 'out/in 流水项目必须分别等于调拨单来源/目标项目(R15-I03)';
    END IF;
  END IF;

  RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

-- R15-I03：调拨明细状态 ↔ 库存事实的提交边界一致性（DEFERRABLE 约束触发器函数）
-- 作用：无论事务内 UPDATE/INSERT 顺序如何，提交时以持久化最终状态重新校验：
--   pending 明细：无 pending/completed 执行记录、无任何 out/in 流水；
--   executed 明细：恰好一条 completed 执行记录、无 pending 执行记录、恰好一出一入流水、
--                  target_batch_id 非空；
--   cancelled 明细：无 pending/completed 执行记录、零流水。
-- 与 T7（fn_check_execution_completion）互为双向闭合：
--   T7 保证 completed execution 必有一条 executed 明细 + 流水字段与明细最终值一致；
--   本函数保证 executed 明细必有 completed execution + 一出一入流水。
-- 两者均在 COMMIT 时执行，任一步失败整笔事务回滚，不存在部分库存事实。
CREATE OR REPLACE FUNCTION fn_check_stl_execution_consistency() RETURNS trigger AS $$
DECLARE
  v_line          record;
  v_completed_cnt int;
  v_pending_cnt   int;
  v_out_cnt       int;
  v_in_cnt        int;
BEGIN
  -- 提交时重新读取持久化明细（不得依赖 NEW 镜像）
  SELECT * INTO v_line
    FROM public.stock_transfer_lines
   WHERE tenant_id = NEW.tenant_id AND id = NEW.id;
  IF NOT FOUND THEN
    RETURN NULL;
  END IF;

  SELECT count(*) FILTER (WHERE e.status = 'completed'),
         count(*) FILTER (WHERE e.status = 'pending')
    INTO v_completed_cnt, v_pending_cnt
    FROM public.stock_transfer_executions e
   WHERE e.tenant_id = v_line.tenant_id AND e.transfer_line_id = v_line.id;

  SELECT count(*) FILTER (WHERE m.transfer_line_key = 'out'),
         count(*) FILTER (WHERE m.transfer_line_key = 'in')
    INTO v_out_cnt, v_in_cnt
    FROM public.stock_moves m
    JOIN public.stock_transfer_executions e
      ON e.tenant_id = m.tenant_id AND e.id = m.transfer_execution_id
   WHERE e.tenant_id = v_line.tenant_id AND e.transfer_line_id = v_line.id;

  IF v_line.status = 'pending' THEN
    IF v_completed_cnt > 0 OR v_pending_cnt > 0 THEN
      RAISE EXCEPTION 'pending 明细提交时不得存在 pending/completed 执行记录(completed=%, pending=%) (R15-I03)',
        v_completed_cnt, v_pending_cnt;
    END IF;
    IF v_out_cnt > 0 OR v_in_cnt > 0 THEN
      RAISE EXCEPTION 'pending 明细不得存在任何库存流水(out=%, in=%) (R15-I03)', v_out_cnt, v_in_cnt;
    END IF;
  ELSIF v_line.status = 'executed' THEN
    IF v_completed_cnt <> 1 OR v_pending_cnt > 0 THEN
      RAISE EXCEPTION 'executed 明细必须恰好一条 completed 执行记录且无 pending 执行(completed=%, pending=%) (R15-I03)',
        v_completed_cnt, v_pending_cnt;
    END IF;
    IF v_out_cnt <> 1 OR v_in_cnt <> 1 THEN
      RAISE EXCEPTION 'executed 明细必须恰好一出一入流水(out=%, in=%) (R15-I03)', v_out_cnt, v_in_cnt;
    END IF;
    IF v_line.target_batch_id IS NULL THEN
      RAISE EXCEPTION 'executed 明细的 target_batch_id 必须非空(R15-I03)';
    END IF;
  ELSIF v_line.status = 'cancelled' THEN
    IF v_completed_cnt > 0 OR v_pending_cnt > 0 THEN
      RAISE EXCEPTION 'cancelled 明细不得存在 pending/completed 执行记录(R15-I03)';
    END IF;
    IF v_out_cnt > 0 OR v_in_cnt > 0 THEN
      RAISE EXCEPTION 'cancelled 明细不得存在任何库存流水(R15-I03)';
    END IF;
  ELSE
    RAISE EXCEPTION '非法明细状态 % (R15-I03)', v_line.status;
  END IF;

  RETURN NULL;
END;
$$ LANGUAGE plpgsql;

**R14-I02：stock_transfers 表头字段冻结触发器（补 R13 缺失的表头保护）**

字段修改边界（状态：draft → approved → executed；draft/任意非终态 → cancelled）：

| 字段 | draft | approved（已批未执行） | executed | cancelled |
|---|---|---|---|---|
| tenant_id | 不可变 | 不可变 | 不可变 | 不可变 |
| source_project_id / target_project_id | 仅 draft→draft 可改，且需变更前后双端授权（R15-I01） | 冻结 | 冻结 | 冻结 |
| source_warehouse_id / target_warehouse_id | 仅 draft→draft 可改，且需变更前后双端授权（R15-I01） | 冻结 | 冻结 | 冻结 |
| transfer_number | 不可变（唯一单号） | 不可变 | 不可变 | 不可变 |
| status | 按状态机迁移 | 按状态机迁移 | 终态 | 终态 |
| approved_by/approved_at/executed_at | 由状态迁移事务写入 | 同左 | 终态后冻结 | 冻结 |

关键反滥用场景（任务书 5.2）：RLS 的 OR 项目范围只证明调用者"至少属于一端项目"，并不授权改写另一端归属。**R15-I01 更正**：Round 14 声称"draft 阶段的两端项目修改由 RLS WITH CHECK 的 AND 条件约束"是错误结论——该策略实际是 OR，且 WITH CHECK 看不到 OLD；U1（仅 P1）把 P1→P2 的 target_project_id 改成 P3 时，NEW.source_project_id 仍为 P1，WITH CHECK 通过。因此端点变更授权**必须**由本触发器独立判定：

1. 只允许 `draft→draft` 的纯草稿更新修改端点（不得与状态迁移同语句）；
2. 该调拨不存在任何执行记录（含 cancelled execution）；
3. 调用者为公司管理员，或**变更前两端项目与变更后两端项目全部落入** `fn_current_project_scope()`（证明其同时管理新旧两端，而不是只看 NEW 的 OR）；
4. 项目仓必须属于对应的 source/target 项目，公司仓不限制；
5. 进入 approved 后两端端点一律冻结，terminal 整行业务字段冻结。

单侧成员仍可在 INSERT 时发起跨项目调拨（RLS insert 的 OR 仅用于"发起申请"），也可在不改端点的前提下推进状态/取消；但不能修改已存在单据的任一端点。若业务要求单侧成员修改本端字段，需业务决策（PD-16 OPEN，当前 fail-closed 禁止）。

```sql
-- R15-I01：调拨单表头冻结 + 端点变更授权。
-- SECURITY INVOKER（默认）：只做 OLD/NEW 行内比较 + 读取已验证上下文辅助函数；
-- 对 executions/lines/moves/warehouses 的查询均在调用者 RLS 上下文内，不提升任何角色权限。
-- 关键：OLD/NEW 双端比较是 RLS WITH CHECK 无法表达的，必须由触发器承担。
CREATE OR REPLACE FUNCTION fn_check_transfer_header_freeze() RETURNS trigger AS $$
DECLARE
  v_scope      uuid[]  := public.fn_current_project_scope();
  v_admin      boolean := COALESCE(public.fn_is_company_admin(), false);
  v_wh_type    varchar;
  v_wh_project uuid;
BEGIN
  -- (1) 全状态不可变列
  IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
    RAISE EXCEPTION 'stock_transfers.tenant_id 不可修改(R14-I02)';
  END IF;
  IF NEW.transfer_number IS DISTINCT FROM OLD.transfer_number THEN
    RAISE EXCEPTION 'stock_transfers.transfer_number 不可修改(R14-I02)';
  END IF;

  -- (2) 状态机：draft→approved→executed 单向推进；任意非终态→cancelled；终态不可回退/互跳
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF OLD.status = 'draft'     AND NEW.status IN ('approved', 'cancelled') THEN NULL;
    ELSIF OLD.status = 'approved' AND NEW.status IN ('executed', 'cancelled') THEN NULL;
    ELSE
      RAISE EXCEPTION '调拨单状态非法迁移 %→%(R14-I02)', OLD.status, NEW.status;
    END IF;
  END IF;

  -- (3) executed / cancelled 终态：业务字段与状态冻结（updated_at 系统列除外）
  IF OLD.status IN ('executed', 'cancelled') THEN
    IF NEW.source_project_id    IS DISTINCT FROM OLD.source_project_id
       OR NEW.target_project_id IS DISTINCT FROM OLD.target_project_id
       OR NEW.source_warehouse_id IS DISTINCT FROM OLD.source_warehouse_id
       OR NEW.target_warehouse_id IS DISTINCT FROM OLD.target_warehouse_id
       OR NEW.status             IS DISTINCT FROM OLD.status
       OR NEW.approved_by        IS DISTINCT FROM OLD.approved_by
       OR NEW.approved_at        IS DISTINCT FROM OLD.approved_at
       OR NEW.executed_at        IS DISTINCT FROM OLD.executed_at THEN
      RAISE EXCEPTION '终态调拨单(%)表头业务字段冻结(R14-I02)', OLD.status;
    END IF;
    RETURN NEW;
  END IF;

  -- (4) R15-I01：端点（两端 project_id / warehouse_id）变更的独立授权判定
  IF NEW.source_project_id     IS DISTINCT FROM OLD.source_project_id
     OR NEW.target_project_id  IS DISTINCT FROM OLD.target_project_id
     OR NEW.source_warehouse_id IS DISTINCT FROM OLD.source_warehouse_id
     OR NEW.target_warehouse_id IS DISTINCT FROM OLD.target_warehouse_id THEN

    -- 4.1 只允许 draft→draft 的纯草稿编辑（不得与状态迁移同语句）
    IF OLD.status <> 'draft' OR NEW.status <> 'draft' THEN
      RAISE EXCEPTION '两端项目/仓库只能在 draft→draft 的纯草稿更新中修改(R15-I01)';
    END IF;

    -- 4.2 存在任何执行尝试（含 cancelled execution）即禁止改端点，避免历史语义歧义
    IF EXISTS (
      SELECT 1 FROM public.stock_transfer_executions e
       WHERE e.tenant_id = NEW.tenant_id AND e.transfer_id = NEW.id
    ) THEN
      RAISE EXCEPTION '存在执行记录的调拨单禁止修改两端项目/仓库(R15-I01)';
    END IF;

    -- 4.3 调用者必须同时管理"变更前"和"变更后"的两端项目，或为数据面公司管理员。
    --     单侧成员可在 INSERT 时发起跨项目调拨（RLS insert 的 OR 仅用于发起申请），
    --     但不能修改已存在单据的任一端点——这正是 R15 修复的第三项目越权路径。
    IF NOT v_admin THEN
      IF NOT (
        COALESCE(OLD.source_project_id = ANY(v_scope), false)
        AND COALESCE(OLD.target_project_id = ANY(v_scope), false)
        AND COALESCE(NEW.source_project_id = ANY(v_scope), false)
        AND COALESCE(NEW.target_project_id = ANY(v_scope), false)
      ) THEN
        RAISE EXCEPTION '修改调拨单两端项目/仓库要求同时具备变更前后两端项目的管理范围（或公司管理员）(R15-I01)';
      END IF;
    END IF;

    -- 4.4 仓库-项目归属：项目仓必须属于对应项目；公司仓（project_id IS NULL）不受项目归属限制
    SELECT w.warehouse_type, w.project_id INTO v_wh_type, v_wh_project
      FROM public.warehouses w
     WHERE w.tenant_id = NEW.tenant_id AND w.id = NEW.source_warehouse_id;
    IF NOT FOUND THEN RAISE EXCEPTION '来源仓库不存在或跨租户(R15-I01)'; END IF;
    IF v_wh_type = 'project' AND v_wh_project IS DISTINCT FROM NEW.source_project_id THEN
      RAISE EXCEPTION '来源项目仓必须属于调拨单来源项目(R15-I01)';
    END IF;

    SELECT w.warehouse_type, w.project_id INTO v_wh_type, v_wh_project
      FROM public.warehouses w
     WHERE w.tenant_id = NEW.tenant_id AND w.id = NEW.target_warehouse_id;
    IF NOT FOUND THEN RAISE EXCEPTION '目标仓库不存在或跨租户(R15-I01)'; END IF;
    IF v_wh_type = 'project' AND v_wh_project IS DISTINCT FROM NEW.target_project_id THEN
      RAISE EXCEPTION '目标项目仓必须属于调拨单目标项目(R15-I01)';
    END IF;
  END IF;

  -- (5) R15-I03：取消必须证明尚无任何已执行明细/库存事实
  IF NEW.status = 'cancelled' AND OLD.status IS DISTINCT FROM 'cancelled' THEN
    IF EXISTS (SELECT 1 FROM public.stock_transfer_executions e
                WHERE e.tenant_id = NEW.tenant_id AND e.transfer_id = NEW.id AND e.status = 'completed')
       OR EXISTS (SELECT 1 FROM public.stock_transfer_lines l
                   WHERE l.tenant_id = NEW.tenant_id AND l.transfer_id = NEW.id AND l.status = 'executed')
       OR EXISTS (SELECT 1 FROM public.stock_moves m
                    JOIN public.stock_transfer_executions e
                      ON e.tenant_id = m.tenant_id AND e.id = m.transfer_execution_id
                   WHERE e.tenant_id = NEW.tenant_id AND e.transfer_id = NEW.id) THEN
      RAISE EXCEPTION '存在已执行明细/已完成执行记录/库存流水的调拨单禁止取消(R15-I03)';
    END IF;
  END IF;

  -- (6) R15-I03：表头置 executed 必须证明全部明细已终态且至少一条已执行
  IF NEW.status = 'executed' AND OLD.status IS DISTINCT FROM 'executed' THEN
    IF EXISTS (SELECT 1 FROM public.stock_transfer_lines l
                WHERE l.tenant_id = NEW.tenant_id AND l.transfer_id = NEW.id AND l.status = 'pending') THEN
      RAISE EXCEPTION '存在 pending 明细时调拨单不得置为 executed(R15-I03)';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM public.stock_transfer_lines l
                    WHERE l.tenant_id = NEW.tenant_id AND l.transfer_id = NEW.id AND l.status = 'executed') THEN
      RAISE EXCEPTION '不存在已执行明细时调拨单不得置为 executed(R15-I03)';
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

-- R14-I02：调拨单表头冻结（两端项目/仓库离开 draft 即不可改，终态整行冻结）
CREATE TRIGGER trg_transfer_header_freeze
  BEFORE UPDATE ON public.stock_transfers FOR EACH ROW
  EXECUTE FUNCTION fn_check_transfer_header_freeze();

-- trg_stl_immutable（R15 增强版 fn_check_stl_immutable）已在 §6.6.4 RLS 区块随表注册，此处不重复注册
-- R15-I01：表头端点变更授权判定矩阵（真实 PG 未执行，全部 NOT TESTED）
--   角色：U1={P1}、U2={P2}、U3={P1,P2}、U4={}、U5=公司管理员、U6=其他租户
--   `status-only` = 仅改 status/approved_by 等非端点列；`endpoint` = 改 project/warehouse 列
--
--   | 场景/角色 | U1 | U2 | U3 | U4 | U5 | U6 |
--   |---|---|---|---|---|---|---|
--   | 读取 P1→P2 调拨 | 可(源) | 可(目标) | 可 | 不可 | 可 | 不可(跨租户) |
--   | status-only P1→P2（如取消，无已执行明细） | 可(RLS OR) | 可 | 可 | 不可 | 可 | 不可 |
--   | draft P1→P2 改 target=P3 | 触发器拒绝 | 触发器拒绝 | 拒绝(P3越界) | RLS拒绝 | 允许 | RLS拒绝 |
--   | draft P1→P2 改写为 P2→P1 | 拒绝(OLD P2 不在范围) | 拒绝(OLD P1 不在范围) | 允许(新旧双端均在) | RLS拒绝 | 允许 | RLS拒绝 |
--   | draft P1→P2 改 source仓库(仍属P1) | 拒绝(旧目标P2不在范围) | 拒绝 | 允许 | RLS拒绝 | 允许 | RLS拒绝 |
--   | approved/executed/cancelled 改任一端点 | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 拒绝 |
--   | draft 且已有执行记录时改端点 | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 拒绝 | 拒绝 |
--
-- 结论：OR 只用于"行参与方可见/可推进状态"；端点变更一律要求 OLD/NEW 双端 AND 授权或管理员，
-- 不存在"单一 OR 证明两端均有权"的路径。单侧成员发起（INSERT）与后续端点编辑是两种权限。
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

-- 延迟约束触发器：执行记录转 completed 时校验配对流水（Round 9，T7；R15-I03 扩展）
CREATE CONSTRAINT TRIGGER trg_execution_completion_reg
  AFTER INSERT OR UPDATE ON public.stock_transfer_executions
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  EXECUTE FUNCTION fn_check_execution_completion();

-- R15-I03：延迟约束触发器——明细状态与执行记录/流水在提交时双向闭合
CREATE CONSTRAINT TRIGGER trg_stl_execution_consistency_reg
  AFTER INSERT OR UPDATE ON public.stock_transfer_lines
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  EXECUTE FUNCTION fn_check_stl_execution_consistency();
```

**R15-I03：调拨明细最终确认与库存流水的唯一合法事务时序**

R15 之前的设计缺口：`fn_check_stl_immutable` 允许在 `pending→executed` 的同一条 UPDATE 中修改 quantity/batch/material；且没有任何约束要求 `executed` 明细必须存在 completed execution 与 out/in 流水。因此 `UPDATE line SET status='executed', quantity=...` 可以在没有库存事实的情况下提交。R15 采用**方案 A（延迟约束触发器 + 强制时序）**，不新增 SECURITY DEFINER 业务函数，也不让 cp_app 绕过普通 DML：

1. **唯一合法时序**（全部在同一事务内）：
   - 锁调拨单（approved）→ 锁明细（pending）；
   - 在 pending 状态完成最终确认（quantity/target_batch_id/material_id/unit_cost 等，单独 UPDATE）；
   - 插入 execution（pending）；
   - 插入 out 流水、in 流水（`fn_check_move_project` 要求 execution=pending 且 line=pending）；
   - 更新 execution=completed（T7 延迟校验）；
   - 单独 UPDATE 明细 status=executed（该语句不得同时改任何业务字段）；
   - 全部明细终态后，表头 status=executed；
   - 写 Outbox；COMMIT。
2. **提交边界双向闭合**：
   - `trg_execution_completion_reg`（T7）：completed execution ⇒ 对应明细必须 executed，且 out/in 的批次/物料/数量/项目与明细最终值一致；
   - `trg_stl_execution_consistency_reg`：executed 明细 ⇒ 恰好一条 completed execution、恰好一出一入，pending 明细零执行/零流水，cancelled 明细零流水；
   - `trg_transfer_pair_complete_reg`：每条 execution 恰好一出一入且数量相等；
   - 任意一步失败 → COMMIT 时报错，整笔事务回滚，无部分库存事实。
3. **并发**：新增部分唯一索引 `uq_ste_completed_per_line`（见 §6.6.5 唯一索引）保证同一明细至多一条 completed execution；第二个并发事务在状态置 completed 时命中 23505，整事务回滚；明细行锁 + `WHERE status='pending'` 条件避免重复执行。
4. **禁止的路径**：直接 INSERT executed 明细（触发器拒绝）；`pending→executed` 同语句改字段（触发器拒绝）；execution completed 后补流水（`fn_check_move_project` 要求 pending）；cancelled 明细插流水（同上）；executed 明细再 UPDATE（整行冻结）；表头有已执行明细/流水时取消（header freeze 拒绝）；存在 pending 明细时表头置 executed（header freeze 拒绝）。
5. **PD 边界**：表头 executed 的推进时机（全部明细完成后）在本设计中作为 fail-closed 约束；若业务要求"部分明细执行即表头 executed"，需业务决策（PD-17 OPEN）。
6. **跨项目执行授权（R15 复核新增）**：`fn_check_execution_status` INSERT 在 `source_project_id <> target_project_id` 时，要求调用者同时具备两端项目范围或公司管理员；单侧成员可发起（INSERT draft）、查看、推进状态，但不能独立创建执行记录，从而阻断"单侧发起→自行审批→自行执行"。审批层级仍由 PD-11 决定，单侧执行是否允许为 PD-19 OPEN；当前 fail-closed。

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
**R15 新增验证条件**：单侧成员把调拨目标改成第三项目被触发器拒绝；调拨改写为反向两端被拒（除非同时管理新旧两端或公司管理员）；SECURITY DEFINER 函数传入其他租户/无权项目返回 fail-closed TRUE；executed 明细必须存在恰好一条 completed execution 与一出一入流水；pending→executed 不得同语句改数量/批次/物料；cancelled 明细零流水；两个并发会话执行同一明细至多一个成功；表头取消/置 executed 的执行事实边界；ActualCost 同键同参幂等、同键异参 409。

### 6.5 复合外键完整清单（Round 3 交付物）

以下为全部复合外键映射。**目标唯一键列 = 目标表必须存在的 UNIQUE/PRIMARY KEY**，均已并入对应数据字典表定义。

> **D-10 决策（项目负责人批准方案 A，2026-12-13 会话内明确批准；签署凭证 PENDING）**：`project_teams` 不设 `role_id` 字段，原 `project_teams(tenant_id, role_id) → roles` 外键（FK-05）已撤销，其原 `DESIGN_PASS` 一并撤销；项目角色归属统一由 `user_roles` 表达。本清单已同步删除该行；FK 审计表中 FK-05 保留为 `REMOVED` 记录，编号不复用。**该决策不构成 DDL、ORM/Alembic 或任何实施授权。**

| 源表 | 源字段 | 目标表 | 目标字段 | 目标唯一键 |
|---|---|---|---|---|
| projects | (tenant_id, group_id) | project_groups | (tenant_id, id) | UNIQUE (tenant_id, id) |
| projects | (tenant_id, project_manager_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
| project_teams | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| project_teams | (tenant_id, user_id) | users | (tenant_id, id) | UNIQUE (tenant_id, id) |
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

**R13 全量 FK 逐条静态审计（不沿用历史 57/57 结论，重新计数）**

审计口径：本项目无真实数据库，全部结论为**文档级静态审计**，状态词 DESIGN_PASS（设计文档内证据链闭合）/ UNKNOWN（证据不足，不计 PASS）。审计维度：①源字段存在；②目标字段存在；③目标 UNIQUE/PK 存在；④复合列顺序匹配；⑤NULL 语义；⑥tenant/project 复合键正确。

计数修正：上表实际 **58 条**（R11-B05 新增 actual_costs 自引用 FK 后为 58；历史报告"57/57"为旧计数，R13 起以 58 为准）。

**D-10 后的计数**：项目负责人于 2026-12-13 批准方案 A，撤销 FK-05（`project_teams(tenant_id, role_id) → roles`）后，**有效复合外键为 57 条**（58 − 1）；FK-05 编号不复用，审计表中保留 `REMOVED` 记录。57 条均为文档级静态 `DESIGN_PASS`，真实 PostgreSQL 约束创建验证全部 `NOT TESTED`。

| # | 源表.源字段 → 目标 | ① | ② | ③ | ④ | ⑤NULL 语义 | ⑥租户/项目键 | 结论 |
|---|---|---|---|---|---|---|---|---|
| FK-01 | projects(tenant_id,group_id)→project_groups(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | group_id 可空，FK 仅对非空生效，PG MATCH SIMPLE | tenant 复合 | DESIGN_PASS |
| FK-02 | projects(tenant_id,project_manager_id)→users(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | 经理 NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-03 | project_teams(tenant_id,project_id)→projects(tenant_id,project_id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-04 | project_teams(tenant_id,user_id)→users | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-05 | ~~project_teams(tenant_id,role_id)→roles~~（已撤销，编号不复用） | — | — | — | — | — | — | **REMOVED**（D-10 方案 A 批准，2026-12-13；原 DESIGN_PASS 已撤销） |
| FK-06 | user_roles(tenant_id,user_id)→users | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-07 | user_roles(tenant_id,role_id)→roles | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-08 | user_roles(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | 公司角色 NULL，项目角色 NOT NULL（05 §3.6.1） | tenant+project | DESIGN_PASS |
| FK-09 | role_permissions(tenant_id,role_id)→roles | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-10 | role_permissions.permission_id→permissions.id | ✓ | ✓ | PK(id)§10 | 单列 | NOT NULL | GLOBAL_REFERENCE 无 tenant，符合唯一根模型 | DESIGN_PASS |
| FK-11 | wbs(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-12 | wbs(tenant_id,project_id,parent_id)→wbs(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | 根节点 parent_id NULL | 自引用，三列同序 | DESIGN_PASS |
| FK-13 | wbs(tenant_id,owner_id)→users | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant 复合 | DESIGN_PASS |
| FK-14 | tasks(tenant_id,project_id,wbs_id)→wbs(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project，目标三列同序 | DESIGN_PASS |
| FK-15 | task_links(...,predecessor_id)→tasks(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-16 | task_links(...,successor_id)→tasks | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-17 | plan_baselines(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-18 | baseline_items(...,baseline_id)→plan_baselines(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project 同序 | DESIGN_PASS |
| FK-19 | budgets(...,wbs_id)→wbs(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project 同序 | DESIGN_PASS |
| FK-20 | budgets(tenant_id,category_id)→cost_categories(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-21 | budgets(...,baseline_id)→plan_baselines(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-22 | actual_costs(...,wbs_id)→wbs(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-23 | actual_costs(...,task_id)→tasks(tenant_id,project_id,id) | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-24 | actual_costs(tenant_id,category_id)→cost_categories | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-25 | purchase_reqs(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-26 | purchase_reqs(...,wbs_id)→wbs | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-27 | purchase_orders(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-28 | purchase_orders(tenant_id,supplier_id)→suppliers | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-29 | purchase_orders(tenant_id,warehouse_id)→warehouses | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant 复合 | DESIGN_PASS |
| FK-30 | goods_receipts(tenant_id,po_id)→purchase_orders(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-31 | stock_batches(tenant_id,warehouse_id)→warehouses | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-32 | stock_batches(tenant_id,material_id)→materials | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-33 | stock_moves(tenant_id,batch_id)→stock_batches(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-34 | stock_moves(tenant_id,transfer_execution_id)→stock_transfer_executions(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | 非调拨流水 NULL | tenant 复合 | DESIGN_PASS |
| FK-35 | stock_transfers(tenant_id,source_warehouse_id)→warehouses | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-36 | stock_transfers(tenant_id,target_warehouse_id)→warehouses | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-37 | stock_transfers(tenant_id,source_project_id)→projects(tenant_id,project_id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL（业务字段非项目归属列，类型 TENANT_LEVEL） | tenant+project | DESIGN_PASS |
| FK-38 | stock_transfers(tenant_id,target_project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-39 | stock_transfer_lines(tenant_id,transfer_id)→stock_transfers(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-40 | stock_transfer_lines(tenant_id,source_batch_id)→stock_batches | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-41 | stock_transfer_lines(tenant_id,material_id)→materials | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-42 | stock_transfer_lines(tenant_id,target_batch_id)→stock_batches | ✓ | ✓ | ✓§10 | ✓ | pending 阶段 NULL，执行前回填 | tenant 复合 | DESIGN_PASS |
| FK-43 | stock_transfer_executions(tenant_id,transfer_id)→stock_transfers | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-44 | stock_transfer_executions(tenant_id,transfer_id,transfer_line_id)→stock_transfer_lines(tenant_id,transfer_id,id) | ✓ | ✓ | ✓§10（R10-I01-A 键） | ✓三列同序 | NOT NULL | 复合 FK 强制 execution 与 line 同调拨单 | DESIGN_PASS |
| FK-45 | reversal_requests(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant+project | DESIGN_PASS |
| FK-46 | reversal_request_lines(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | NOT NULL（R10-B05） | tenant+project | DESIGN_PASS |
| FK-47 | actual_costs(tenant_id,reversal_request_id)→reversal_requests(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | normal 行 NULL；reversal 行 NOT NULL（08 §3.1 CHECK） | tenant 复合 | DESIGN_PASS |
| FK-48 | actual_costs(tenant_id,reversal_of_id)→actual_costs(tenant_id,id)（自引用，R11-B05） | ✓ | ✓ | **见 U-01** | ✓ | normal 行 NULL；reversal 行 NOT NULL | tenant 复合，禁止跨租户冲正 | DESIGN_PASS（附 U-01） |
| FK-49 | reversal_request_lines(tenant_id,request_id)→reversal_requests(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-50 | reversal_request_lines(tenant_id,original_fact_id)→actual_costs(tenant_id,id) | ✓ | ✓ | **见 U-01** | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS（附 U-01） |
| FK-51 | reversal_request_lines(tenant_id,reversal_fact_id)→actual_costs(tenant_id,id) | ✓ | ✓ | **见 U-01** | ✓ | 初始 NULL，完成回填 | tenant 复合 | DESIGN_PASS（附 U-01） |
| FK-52 | material_issue_lines(tenant_id,issue_id)→material_issues(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-53 | material_issue_lines(tenant_id,batch_id)→stock_batches | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-54 | material_issues(tenant_id,project_id,wbs_id)→wbs | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-55 | material_issues(tenant_id,warehouse_id)→warehouses | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |
| FK-56 | warehouses(tenant_id,project_id)→projects | ✓ | ✓ | ✓§10 | ✓ | 公司仓 NULL；项目仓 CHECK NOT NULL | tenant+project | DESIGN_PASS |
| FK-57 | plant_hours(tenant_id,project_id,wbs_id)→wbs | ✓ | ✓ | ✓§10 | ✓ | 可空 | tenant+project 同序 | DESIGN_PASS |
| FK-58 | plant_hours(tenant_id,plant_id)→plants(tenant_id,id) | ✓ | ✓ | ✓§10 | ✓ | NOT NULL | tenant 复合 | DESIGN_PASS |

审计发现（UNKNOWN 不计 PASS；本轮无 UNKNOWN，以下为文档缺口，非 FK 失败）：

- **U-01（文档缺口，HOLD）**：05 §10 被引用唯一键总表未登记 `actual_costs UNIQUE (tenant_id, id)`，而 FK-48/50/51 三条外键均以它为目标键。actual_costs 主键为 id，`(tenant_id, id)` 唯一性事实上成立（id 单列已唯一），但复合 FK 要求目标存在**显式匹配的 UNIQUE/PK 约束**——PG 不接受仅以单列 PK 作为两列复合 FK 的目标。实施期 Alembic 必须显式创建 `CREATE UNIQUE INDEX uq_actual_costs_tenant_id ON actual_costs (tenant_id, id)`（或等价表约束），否则 FK-48/50/51 DDL 会失败。本轮在 05 §10 补登记该键（见数据字典修订），实施动作仍属 backlog，真实库 NOT TESTED。
- **U-02（计数修正）**：历史 Round 11/12 报告"57/57 PASS"与清单实际行数不符；R13 重新计数为 58 条，58 条静态 DESIGN_PASS，0 条 UNKNOWN。真实 PostgreSQL 约束创建验证全部 NOT TESTED。**D-10（2026-12-13）撤销 FK-05 后，有效复合外键为 57 条；58 为撤销前计数，FK-05 编号不复用。**
- **U-03（NULL 语义集中点）**：可空复合 FK（FK-08/12/21/23/26/29/34/42/47/48/51/54/56）依赖 PG 默认 MATCH SIMPLE（任一列 NULL 则整约束跳过）。这些 FK 的源列均为"整组可空"而非"部分列可空"，与 MATCH SIMPLE 语义一致；若实施期出现组内部分 NOT NULL 的列组合，须改 MATCH FULL——列入实施验收（NOT TESTED）。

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
  v_line_request_id       uuid;     -- INSERT 分支: 来自 request_line.request_id
  v_line_original_fact    uuid;     -- INSERT 分支: 来自 request_line.original_fact_id
  v_line_no               integer;  -- R13-B05: 来自 request_line.line_no
  v_line_project          uuid;     -- R16-B01: 来自 request_line.project_id
  v_line_amount           numeric(18,2); -- R16-B02: line.reversal_amount
  v_line_qty              numeric(18,4); -- R16-B02: line.reversal_qty
  v_line_status           varchar(20);   -- R16-B01: line.status
  v_line_fact_id          uuid;     -- R16-B01: line.reversal_fact_id
  v_fact_request_id       uuid;     -- UPDATE 分支: 来自 actual_costs.reversal_request_id
  v_fact_original_fact    uuid;     -- UPDATE 分支: 来自 actual_costs.reversal_of_id
  v_fact_idempotency_key  varchar(255); -- R13-B05: 来自 actual_costs.idempotency_key
  v_fact_project          uuid;     -- R16-B01: 来自 actual_costs.project_id
  v_fact_amount           numeric(18,2); -- R16-B02
  v_fact_qty              numeric(18,4); -- R16-B02
  v_fact_posting          varchar(20);   -- R16-B02
BEGIN
  -- ================================================================
  -- 场景 1: BEFORE INSERT actual_costs (新插入 reversal_fact)
  -- 必须找到对应的 request_line 并对齐
  -- ================================================================
  IF TG_OP = 'INSERT' THEN
    -- reversal_fact 必须属于一个真实 reversal_request
    -- (FK reversal_request_id → reversal_requests.id 已保证 FK 存在性,
    --  触发器校验的是 reversal_of_id 与 line.original_fact_id 对齐)

    -- R13-B05 修复：按 idempotency_key 精确定位唯一 request_line。
    -- 事实依据：08 §3.2 规定 reversal_fact 与 request_line 共享同一幂等键
    --   reversal:{request_id}:{line_no}，且两表均有 UNIQUE (tenant_id, idempotency_key)，
    --   故该查询保证至多一行，SELECT INTO 不可能触发 too_many_rows。
    -- Round 12 旧写法按 (request_id, original_fact_id) 定位，但该组合无 UNIQUE 约束：
    --   若同一请求内两行引用同一 original_fact（PD-14 OPEN，业务未决），旧写法会抛
    --   too_many_rows 使整个事务失败；新写法在 PD-14 任一结论下都正确。
    SELECT request_id, original_fact_id, line_no, project_id,
           reversal_amount, reversal_qty, status, reversal_fact_id
      INTO v_line_request_id, v_line_original_fact, v_line_no, v_line_project,
           v_line_amount, v_line_qty, v_line_status, v_line_fact_id
      FROM public.actual_cost_reversal_request_lines
     WHERE tenant_id      = NEW.tenant_id
       AND idempotency_key = NEW.idempotency_key;

    IF NOT FOUND THEN
      -- R12-B05 修复: Round 11 原来允许找不到 line 继续执行(孤立 reversal_fact)
      -- 这违反四层关系闭合原则。事务顺序 line 在 fact 前插入 → 找不到就是非法
      RAISE EXCEPTION '孤立 reversal_fact 拒绝: 找不到 idempotency_key=% 的 request_line (tenant=%)——请先插入 request 和 request_line',
        NEW.idempotency_key, NEW.tenant_id;
    END IF;

    -- R16-B01：事实插入时 line 必须是 pending 且尚未绑定事实。
    -- 防止已完成/已绑定事实的 line 被第二条事实"补插"，也防止 pending→completed 后重放。
    IF v_line_status <> 'pending' THEN
      RAISE EXCEPTION 'R16-B01: reversal_fact 插入要求 request_line.status=pending，当前=%', v_line_status;
    END IF;
    IF v_line_fact_id IS NOT NULL THEN
      RAISE EXCEPTION 'R16-B01: request_line 已绑定 reversal_fact_id=%，禁止再插入事实', v_line_fact_id;
    END IF;
    IF NEW.posting_type <> 'reversal' THEN
      RAISE EXCEPTION 'R16-B02: 冲正事实 posting_type 必须为 reversal';
    END IF;

    -- 双向引用必须精确对齐
    IF NEW.reversal_request_id <> v_line_request_id THEN
      RAISE EXCEPTION 'reversal_fact.reversal_request_id 必须等于 request_line.request_id';
    END IF;
    IF NEW.reversal_of_id <> v_line_original_fact THEN
      RAISE EXCEPTION 'reversal_fact.reversal_of_id 必须等于 request_line.original_fact_id';
    END IF;
    -- R13-B05：幂等键内含 line_no，回查行的 line_no 必须能被键格式解释；
    -- 共享键 + 双方 UNIQUE 已在约束层证明 line↔fact 一一对应，此处为防御性断言。
    IF NEW.idempotency_key <> ('reversal:' || NEW.reversal_request_id::text || ':' || v_line_no::text) THEN
      RAISE EXCEPTION 'reversal_fact 幂等键与 request_line.line_no 不一致: fact=%, line_no=%',
        NEW.idempotency_key, v_line_no;
    END IF;

    -- R16-B01/B02：项目归属与金额/数量必须在事实首次生成时就一致，不能等幂等重试才发现
    IF NEW.project_id IS DISTINCT FROM v_line_project THEN
      RAISE EXCEPTION 'R16-B01: reversal_fact.project_id(%) <> request_line.project_id(%)',
        NEW.project_id, v_line_project;
    END IF;
    IF v_line_amount IS NULL OR v_line_qty IS NULL
       OR v_line_amount <= 0 OR v_line_qty <= 0 THEN
      RAISE EXCEPTION 'R16-B02: request_line 金额/数量必须为正数口径 (amount=%, qty=%)',
        v_line_amount, v_line_qty;
    END IF;
    IF NEW.amount >= 0 OR NEW.qty >= 0 THEN
      RAISE EXCEPTION 'R16-B02: reversal_fact 金额/数量必须为负数 (amount=%, qty=%)',
        NEW.amount, NEW.qty;
    END IF;
    IF ABS(NEW.amount) <> v_line_amount THEN
      RAISE EXCEPTION 'R16-B02: ABS(fact.amount)=% <> line.reversal_amount=%',
        ABS(NEW.amount), v_line_amount;
    END IF;
    IF ABS(NEW.qty) <> v_line_qty THEN
      RAISE EXCEPTION 'R16-B02: ABS(fact.qty)=% <> line.reversal_qty=%',
        ABS(NEW.qty), v_line_qty;
    END IF;

    -- 同一 request_line 只能有一个 reversal_fact：
    -- R13-B05：真正的并发保证是 actual_costs 的 UNIQUE (tenant_id, idempotency_key)
    -- （fact 键与 line 键同值），并发重复 INSERT 在约束层报 SQLSTATE 23505；
    -- 本 EXISTS 仅提供串行场景下更友好的错误信息，不能替代唯一约束。
    IF EXISTS (
      SELECT 1 FROM public.actual_costs
       WHERE tenant_id = NEW.tenant_id
         AND idempotency_key = NEW.idempotency_key
         AND id <> NEW.id
    ) THEN
      RAISE EXCEPTION '同一 request_line 已存在 reversal_fact(idempotency_key=%), 不允许重复',
        NEW.idempotency_key;
    END IF;

    RETURN NEW;
  END IF;

  -- ================================================================
  -- 场景 2: BEFORE UPDATE actual_cost_reversal_request_lines
  -- R14-B05 修复 R13 的两个真实缺陷：
  --   缺陷①：R13 在 reversal_fact_id 未变化时直接 RETURN NEW，导致保持 fact 指针不变
  --          即可任意改 request_id/original_fact_id/line_no/idempotency_key/project_id/tenant_id，
  --          四层关系与事实反向关联被悄悄破坏；
  --   缺陷②：触发器 WHEN 子句 (NEW.reversal_fact_id IS NOT NULL AND NEW.reversal_fact_id
  --          IS DISTINCT FROM OLD...) 使"非回填类 UPDATE"根本不触发，缺陷①完全无防护。
  -- R14 规则：
  --   (a) 关键关联列 tenant_id/request_id/line_no/original_fact_id/idempotency_key/project_id
  --       在任何 UPDATE 下都不可变（pending 与已回填一视同仁，杜绝靠保持 fact 指针绕过校验）；
  --   (b) reversal_fact_id 只允许 NULL→非 NULL 一次回填，已非空后不得改向、不得清空；
  --   (c) 仅当发生 NULL→非 NULL 回填时，才做 fact 存在性与四层双向对齐校验。
  -- ================================================================
  IF TG_OP = 'UPDATE' THEN
    -- (a) 关键关联列全冻结（无论 reversal_fact_id 是否变化）
    IF NEW.tenant_id         IS DISTINCT FROM OLD.tenant_id
       OR NEW.request_id        IS DISTINCT FROM OLD.request_id
       OR NEW.line_no           IS DISTINCT FROM OLD.line_no
       OR NEW.original_fact_id  IS DISTINCT FROM OLD.original_fact_id
       OR NEW.idempotency_key   IS DISTINCT FROM OLD.idempotency_key
       OR NEW.project_id        IS DISTINCT FROM OLD.project_id THEN
      RAISE EXCEPTION 'request_line 关键关联列(tenant/request/line_no/original_fact/idempotency_key/project)不可修改(R14-B05)';
    END IF;

    -- R16-B02：已生成 reversal_fact 后（无论指针是否已回填）禁止改金额/数量；
    -- 防止"先插事实、后改 line 金额/数量"绕过首次生成时的一致性校验。
    IF NEW.reversal_amount IS DISTINCT FROM OLD.reversal_amount
       OR NEW.reversal_qty IS DISTINCT FROM OLD.reversal_qty THEN
      IF OLD.reversal_fact_id IS NOT NULL
         OR EXISTS (
           SELECT 1 FROM public.actual_costs f
            WHERE f.tenant_id = NEW.tenant_id
              AND f.idempotency_key = NEW.idempotency_key
              AND f.posting_type = 'reversal'
         ) THEN
        RAISE EXCEPTION 'R16-B02: 已生成 reversal_fact 后禁止修改 line.reversal_amount/reversal_qty';
      END IF;
    END IF;

    -- (b) reversal_fact_id 单向、一次性回填
    IF OLD.reversal_fact_id IS NOT NULL
       AND NEW.reversal_fact_id IS DISTINCT FROM OLD.reversal_fact_id THEN
      RAISE EXCEPTION 'reversal_fact_id 已回填(%)后禁止改向或清空(R14-B05)', OLD.reversal_fact_id;
    END IF;

    -- (c) 仅 NULL→非 NULL 的首次回填做四层对齐校验
    IF OLD.reversal_fact_id IS NULL AND NEW.reversal_fact_id IS NOT NULL THEN
      -- 检查 reversal_fact 是否真实存在、同租户（PK 定位，天然唯一）
      SELECT reversal_request_id, reversal_of_id, idempotency_key,
             project_id, amount, qty, posting_type
        INTO v_fact_request_id, v_fact_original_fact, v_fact_idempotency_key,
             v_fact_project, v_fact_amount, v_fact_qty, v_fact_posting
        FROM public.actual_costs
       WHERE id = NEW.reversal_fact_id AND tenant_id = NEW.tenant_id;

      IF NOT FOUND THEN
        RAISE EXCEPTION 'request_line.reversal_fact_id 指向的 reversal_fact 不存在或跨租户';
      END IF;

      -- 双向引用必须精确对齐
      IF v_fact_request_id <> NEW.request_id THEN
        RAISE EXCEPTION 'reversal_fact.reversal_request_id 必须等于 request_line.request_id';
      END IF;
      IF v_fact_original_fact <> NEW.original_fact_id THEN
        RAISE EXCEPTION 'reversal_fact.reversal_of_id 必须等于 request_line.original_fact_id';
      END IF;
      -- R13-B05：回填时 fact 与 line 的幂等键必须同值
      IF v_fact_idempotency_key IS DISTINCT FROM NEW.idempotency_key THEN
        RAISE EXCEPTION 'reversal_fact.idempotency_key(%) 必须等于 request_line.idempotency_key(%)',
          v_fact_idempotency_key, NEW.idempotency_key;
      END IF;

      -- R16-B01/B02：回填时再次校验项目、方向与金额/数量，防止指针指向另一条"字段对齐但金额不符"的事实
      IF v_fact_posting <> 'reversal' THEN
        RAISE EXCEPTION 'R16-B02: 回填目标 fact.posting_type=%（必须 reversal）', v_fact_posting;
      END IF;
      IF v_fact_project IS DISTINCT FROM NEW.project_id THEN
        RAISE EXCEPTION 'R16-B01: fact.project_id(%) <> line.project_id(%)',
          v_fact_project, NEW.project_id;
      END IF;
      IF v_fact_amount >= 0 OR v_fact_qty >= 0 THEN
        RAISE EXCEPTION 'R16-B02: 回填目标 fact 金额/数量必须为负数 (amount=%, qty=%)',
          v_fact_amount, v_fact_qty;
      END IF;
      IF NEW.reversal_amount IS NULL OR NEW.reversal_qty IS NULL
         OR NEW.reversal_amount <= 0 OR NEW.reversal_qty <= 0 THEN
        RAISE EXCEPTION 'R16-B02: line.reversal_amount/reversal_qty 必须为正数 (amount=%, qty=%)',
          NEW.reversal_amount, NEW.reversal_qty;
      END IF;
      IF ABS(v_fact_amount) <> NEW.reversal_amount THEN
        RAISE EXCEPTION 'R16-B02: ABS(fact.amount)=% <> line.reversal_amount=%',
          ABS(v_fact_amount), NEW.reversal_amount;
      END IF;
      IF ABS(v_fact_qty) <> NEW.reversal_qty THEN
        RAISE EXCEPTION 'R16-B02: ABS(fact.qty)=% <> line.reversal_qty=%',
          ABS(v_fact_qty), NEW.reversal_qty;
      END IF;
    END IF;

    RETURN NEW;
  END IF;

  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 注册: reversal_fact INSERT 时校验
CREATE TRIGGER trg_reversal_fact_line_alignment
  BEFORE INSERT ON public.actual_costs FOR EACH ROW
  WHEN (NEW.reversal_request_id IS NOT NULL AND NEW.reversal_of_id IS NOT NULL)
  EXECUTE FUNCTION fn_check_reversal_line_alignment();

-- R14-B05：line 表触发器去掉 WHEN 过滤，确保任何 UPDATE（含 reversal_fact_id 未变的更新）
-- 都进入函数，由函数内部区分"关键列冻结/一次性回填/四层对齐"，不再让非回填 UPDATE 绕过保护。
CREATE TRIGGER trg_reversal_line_fact_alignment
  BEFORE UPDATE ON public.actual_cost_reversal_request_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_reversal_line_alignment();

-- R16-B01/B02：事务提交时的双向闭合验证（DEFERRABLE INITIALLY DEFERRED）。
-- 即时触发器无法看到"同一事务稍后才回填 line"的最终状态，因此必须增加延迟闭合：
--   line 侧：line 存在时，fact 必须同时存在且 line 为 completed + 指针回填 + 全字段一致；
--   fact 侧：reversal fact 存在时，line 必须存在且已完成闭合。
-- 延迟触发器在 COMMIT 时重新查询持久化行（不是 NEW 快照），部分闭合的事务整体失败。
CREATE OR REPLACE FUNCTION fn_check_reversal_closure() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_line record;
  v_fact record;
BEGIN
  SELECT l.id, l.tenant_id, l.request_id, l.line_no, l.original_fact_id,
         l.reversal_fact_id, l.project_id, l.idempotency_key,
         l.reversal_amount, l.reversal_qty, l.status
    INTO v_line
    FROM public.actual_cost_reversal_request_lines l
   WHERE l.tenant_id = NEW.tenant_id
     AND l.idempotency_key = NEW.idempotency_key;

  SELECT f.id, f.tenant_id, f.project_id, f.amount, f.qty, f.posting_type,
         f.reversal_request_id, f.reversal_of_id, f.idempotency_key
    INTO v_fact
    FROM public.actual_costs f
   WHERE f.tenant_id = NEW.tenant_id
     AND f.idempotency_key = NEW.idempotency_key
     AND f.posting_type = 'reversal';

  -- 两者都不存在：本事务没有产生任何闭合对象
  IF v_line.id IS NULL AND v_fact.id IS NULL THEN
    RETURN NULL;
  END IF;

  -- line 存在、fact 不存在：仅 pending / cancelled / failed 且指针为空时合法
  IF v_line.id IS NOT NULL AND v_fact.id IS NULL THEN
    IF v_line.reversal_fact_id IS NOT NULL THEN
      RAISE EXCEPTION 'R16-B01 闭合失败: line.reversal_fact_id=% 但 fact 不存在 (key=%)',
        v_line.reversal_fact_id, NEW.idempotency_key;
    END IF;
    IF v_line.status NOT IN ('pending', 'cancelled', 'failed') THEN
      RAISE EXCEPTION 'R16-B01 闭合失败: line.status=% 但 fact 不存在 (key=%)',
        v_line.status, NEW.idempotency_key;
    END IF;
    RETURN NULL;
  END IF;

  -- fact 存在、line 不存在：非法孤立事实
  IF v_line.id IS NULL AND v_fact.id IS NOT NULL THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: reversal_fact=% 没有对应 request_line (key=%)',
      v_fact.id, NEW.idempotency_key;
  END IF;

  -- 两者都存在：必须 completed + 指针一致 + 全字段一致
  IF v_line.status <> 'completed' THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: 存在 fact 但 line.status=%，必须 completed',
      v_line.status;
  END IF;
  IF v_line.reversal_fact_id IS DISTINCT FROM v_fact.id THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: line.reversal_fact_id(%) <> fact.id(%)',
      v_line.reversal_fact_id, v_fact.id;
  END IF;
  IF v_fact.posting_type <> 'reversal' THEN
    RAISE EXCEPTION 'R16-B02 闭合失败: fact.posting_type=%（必须 reversal）', v_fact.posting_type;
  END IF;
  IF v_fact.reversal_request_id IS DISTINCT FROM v_line.request_id THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: fact.reversal_request_id(%) <> line.request_id(%)',
      v_fact.reversal_request_id, v_line.request_id;
  END IF;
  IF v_fact.reversal_of_id IS DISTINCT FROM v_line.original_fact_id THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: fact.reversal_of_id(%) <> line.original_fact_id(%)',
      v_fact.reversal_of_id, v_line.original_fact_id;
  END IF;
  IF v_fact.idempotency_key IS DISTINCT FROM v_line.idempotency_key THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: fact.idempotency_key(%) <> line.idempotency_key(%)',
      v_fact.idempotency_key, v_line.idempotency_key;
  END IF;
  IF v_fact.project_id IS DISTINCT FROM v_line.project_id THEN
    RAISE EXCEPTION 'R16-B01 闭合失败: fact.project_id(%) <> line.project_id(%)',
      v_fact.project_id, v_line.project_id;
  END IF;
  IF v_fact.amount >= 0 OR v_fact.qty >= 0 THEN
    RAISE EXCEPTION 'R16-B02 闭合失败: fact 金额/数量必须为负 (amount=%, qty=%)',
      v_fact.amount, v_fact.qty;
  END IF;
  IF v_line.reversal_amount IS NULL OR v_line.reversal_qty IS NULL
     OR v_line.reversal_amount <= 0 OR v_line.reversal_qty <= 0 THEN
    RAISE EXCEPTION 'R16-B02 闭合失败: line 金额/数量必须为正 (amount=%, qty=%)',
      v_line.reversal_amount, v_line.reversal_qty;
  END IF;
  IF ABS(v_fact.amount) <> v_line.reversal_amount THEN
    RAISE EXCEPTION 'R16-B02 闭合失败: ABS(fact.amount)=% <> line.reversal_amount=%',
      ABS(v_fact.amount), v_line.reversal_amount;
  END IF;
  IF ABS(v_fact.qty) <> v_line.reversal_qty THEN
    RAISE EXCEPTION 'R16-B02 闭合失败: ABS(fact.qty)=% <> line.reversal_qty=%',
      ABS(v_fact.qty), v_line.reversal_qty;
  END IF;

  RETURN NULL;
END;
$$;

ALTER FUNCTION public.fn_check_reversal_closure() OWNER TO cp_migration;
REVOKE ALL ON FUNCTION public.fn_check_reversal_closure() FROM PUBLIC;
-- 触发器函数不直接暴露给业务角色；触发器以 owner 身份执行

CREATE CONSTRAINT TRIGGER trg_reversal_line_closure
  AFTER INSERT OR UPDATE ON public.actual_cost_reversal_request_lines
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION public.fn_check_reversal_closure();

CREATE CONSTRAINT TRIGGER trg_reversal_fact_closure_insert
  AFTER INSERT ON public.actual_costs
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  WHEN (NEW.posting_type = 'reversal')
  EXECUTE FUNCTION public.fn_check_reversal_closure();

CREATE CONSTRAINT TRIGGER trg_reversal_fact_closure_update
  AFTER UPDATE ON public.actual_costs
  DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW
  WHEN (NEW.posting_type = 'reversal' OR OLD.posting_type = 'reversal')
  EXECUTE FUNCTION public.fn_check_reversal_closure();

-- R16-B02：line 金额/数量正数口径（数据库层 CHECK，不依赖应用层）
ALTER TABLE public.actual_cost_reversal_request_lines
  ADD CONSTRAINT chk_reversal_line_amount_positive CHECK (reversal_amount > 0),
  ADD CONSTRAINT chk_reversal_line_qty_positive    CHECK (reversal_qty > 0);

-- R15-B05：request_line 状态机（R14 只有列级 UPDATE(status) 授权，没有状态转换定义）
-- 状态全集：pending / completed / cancelled / failed（与 05 §5.5.1、08 §3.8 对齐）
--   pending → completed：必须已有 reversal_fact_id（事实已生成且对齐）
--   pending → cancelled：reversal_fact_id 必须为 NULL；已回填事实时禁止直接取消（PD-18 OPEN）
--   pending → failed：reversal_fact_id 必须为 NULL（整请求回滚/失败时无事实）
--   completed / cancelled / failed：终态，状态、事实指针、金额、数量全部冻结
-- 事实指针与状态必须一致：completed ⇔ reversal_fact_id 非空，其余状态 ⇔ 为空。
CREATE OR REPLACE FUNCTION fn_check_reversal_line_status() RETURNS trigger AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status IS DISTINCT FROM 'pending' THEN
      RAISE EXCEPTION 'request_line INSERT 必须以 pending 起步，禁止直接创建 %(R15-B05)', NEW.status;
    END IF;
    IF NEW.reversal_fact_id IS NOT NULL THEN
      RAISE EXCEPTION 'request_line INSERT 时 reversal_fact_id 必须为 NULL(R15-B05)';
    END IF;
    RETURN NEW;
  END IF;

  -- 终态：业务状态/事实指针/金额/数量冻结
  IF OLD.status IN ('completed', 'cancelled', 'failed') THEN
    IF NEW.status IS DISTINCT FROM OLD.status
       OR NEW.reversal_fact_id IS DISTINCT FROM OLD.reversal_fact_id
       OR NEW.reversal_amount  IS DISTINCT FROM OLD.reversal_amount
       OR NEW.reversal_qty     IS DISTINCT FROM OLD.reversal_qty THEN
      RAISE EXCEPTION '% 为 request_line 终态，禁止修改状态/事实指针/金额/数量(R15-B05)', OLD.status;
    END IF;
    RETURN NEW;
  END IF;

  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF OLD.status = 'pending' AND NEW.status = 'completed' THEN
      IF NEW.reversal_fact_id IS NULL THEN
        RAISE EXCEPTION 'pending→completed 必须先回填 reversal_fact_id(R15-B05)';
      END IF;
      -- R16-B02：回填事实指针的同一语句禁止篡改金额/数量，确保首次生成时的一致性不被绕过
      IF NEW.reversal_amount IS DISTINCT FROM OLD.reversal_amount
         OR NEW.reversal_qty IS DISTINCT FROM OLD.reversal_qty THEN
        RAISE EXCEPTION 'R16-B02: pending→completed 同一语句禁止修改 reversal_amount/reversal_qty';
      END IF;
    ELSIF OLD.status = 'pending' AND NEW.status = 'cancelled' THEN
      IF NEW.reversal_fact_id IS NOT NULL THEN
        RAISE EXCEPTION '已回填 reversal_fact 的明细禁止直接取消；是否需要自动冲销待业务决策（PD-18 OPEN）(R15-B05)';
      END IF;
    ELSIF OLD.status = 'pending' AND NEW.status = 'failed' THEN
      IF NEW.reversal_fact_id IS NOT NULL THEN
        RAISE EXCEPTION '已回填 reversal_fact 的明细禁止标记 failed(R15-B05)';
      END IF;
    ELSE
      RAISE EXCEPTION 'request_line 状态非法迁移 %→%(R15-B05)', OLD.status, NEW.status;
    END IF;
  END IF;

  -- 状态 ⇔ 事实指针一致性（任何 UPDATE 都校验）
  IF NEW.status = 'completed' AND NEW.reversal_fact_id IS NULL THEN
    RAISE EXCEPTION 'completed 明细必须回填 reversal_fact_id(R15-B05)';
  END IF;
  IF NEW.status IN ('pending', 'cancelled', 'failed') AND NEW.reversal_fact_id IS NOT NULL THEN
    RAISE EXCEPTION '% 明细不得持有 reversal_fact_id(R15-B05)', NEW.status;
  END IF;

  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reversal_line_status
  BEFORE INSERT OR UPDATE ON public.actual_cost_reversal_request_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_reversal_line_status();
```

**R15-B05：request_line 状态机与取消语义（未决业务规则保持 OPEN）**

| 迁移 | 前置条件 | 结果 | 依据 |
|---|---|---|---|
| pending → completed | reversal_fact_id 非空，且 fact 四层对齐通过 | 允许 | 正向完成 |
| pending → cancelled | reversal_fact_id 为 NULL | 允许；不生成任何 fact | 未执行即取消 |
| pending → failed | reversal_fact_id 为 NULL | 允许；不生成任何 fact | 请求整体失败回滚 |
| completed → * | - | 拒绝 | 终态 |
| cancelled → * | - | 拒绝 | 终态 |
| failed → * | - | 拒绝 | 终态 |
| 已回填 fact 的明细 → cancelled/failed | - | **fail-closed 拒绝**，是否需要自动生成反向冲销事实由业务决定 | **PD-18 OPEN** |

> 不替业务决定"取消已生成冲正事实"的语义：PD-18 决策前，数据库拒绝该路径，避免出现"事实已生成但明细被取消"的不一致。PD-06（数量/金额分离）、PD-14（同请求重复原事实）继续 OPEN。
```

**事务插入顺序（无循环 FK；使用延迟闭合触发器，不使用可延迟外键）**：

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
         ↑ R16-B02：本语句不得同时修改 reversal_amount/reversal_qty；
           金额/数量必须在 Step 2 前定稿，Step 3 事实插入时已按 ABS 对齐
Step 5: UPDATE actual_cost_reversal_requests SET status='completed'
Step 6: INSERT outbox_events (reversal_request:{request_id}:completed, ...)
COMMIT → 延迟闭合触发器重新读取持久化行，验证 line/fact 双向闭合与金额/数量
```

**为什么无循环 FK**：line.reversal_fact_id 是 **可空 FK**，先以 NULL 插入 Step 2，Step 3 生成 reversal_fact.id，Step 4 再 UPDATE 回填。所有 FK 都是单向引用已存在数据，**不新增可延迟外键、不关闭现有 FK**。R16 增加的是 `DEFERRABLE INITIALLY DEFERRED` **约束触发器**（`trg_reversal_line_closure` / `trg_reversal_fact_closure_*`），用于在 COMMIT 时重新读取持久化状态做双向闭合；它不是外键，不改变插入顺序。

**R16-B01/B02 闭合事件（数据库层，不依赖应用层）**：

| 事件 | 触发器/约束 | 校验 |
|---|---|---|
| reversal fact INSERT | `trg_reversal_fact_line_alignment`（BEFORE） | line 存在且 pending、未绑定事实；请求/原事实/项目/幂等键一致；fact 金额/数量为负且 ABS = line 正数 |
| line 回填 `reversal_fact_id` | `trg_reversal_line_fact_alignment`（BEFORE） | 指针 fact 存在且同租户；全字段一致；金额/数量 ABS 一致；指针一次性 |
| line 状态转 completed | `trg_reversal_line_status`（BEFORE） | 必须已有指针；同一语句不得改金额/数量；终态冻结 |
| 已生成 fact 后改 line 金额/数量 | `trg_reversal_line_fact_alignment`（BEFORE） | 拒绝（无论指针是否已回填） |
| 事务提交 | `trg_reversal_line_closure` / `trg_reversal_fact_closure_*`（AFTER DEFERRED） | 重新查询持久化 line + fact；line 存在但 fact 缺失仅允许 pending/cancelled/failed 且无指针；fact 存在则 line 必须 completed + 指针回填 + 全字段/金额/数量一致 |
| 并发重复 fact | `UNIQUE (tenant_id, idempotency_key)` | 23505，唯一可靠并发信号 |

**三层并发保护**：
1. **业务层锁**：按 `original_fact_id` 升序 `FOR UPDATE` 锁定原事实行，防止多请求并发冲正同一原事实
2. **累计上限**：事务内 `SELECT SUM(ABS(amount)) ... FOR UPDATE` 锁内计算已冲正累计，拒绝超额
3. **唯一约束**：`UNIQUE (tenant_id, idempotency_key)` 兜底重复提交（request 级 + line 级 + fact 级三层）

**R13-B05：request_line 唯一匹配与四层关系精确闭合**

1. 唯一性事实核验（逐条对照 05 §5.5.1 与 08 §3.2）：

| 键 | 约束 | 结论 |
|---|---|---|
| request_line `(tenant_id, request_id, line_no)` | UNIQUE | 同一请求内 line_no 唯一 |
| request_line `(tenant_id, idempotency_key)` | UNIQUE（键=`reversal:{request_id}:{line_no}`） | 明细行幂等键租户内唯一 |
| actual_costs `(tenant_id, idempotency_key)` | UNIQUE（reversal 事实与明细行**同键**） | 事实幂等键租户内唯一 |
| `(tenant_id, request_id, original_fact_id)` | **无 UNIQUE 约束** | 同一请求内两行能否引用同一 original_fact 未被数据库禁止 → PD-14 OPEN |

2. PD-14（OPEN，不替业务决策）：同一 reversal_request 内是否允许多条 line 引用同一 original_fact_id（同请求内拆分冲正）。
   - 08 §3.2 明确"同一来源行可有多条 reversal（不同请求或不同行）"，已确认跨请求/跨行多冲正合法；但"同一请求内重复引用同一原事实"无显式业务结论。
   - 在 PD-14 决策前**不得**新增 `UNIQUE (tenant_id, request_id, original_fact_id)`：若业务允许同请求拆分冲正，该约束会错误拒绝合法数据。
   - Round 12 触发器按 `(request_id, original_fact_id)` SELECT INTO：PD-14 允许重复时会抛 too_many_rows（P0 实现期真实故障路径）。R13 改为按 idempotency_key 定位，在 PD-14 两种结论下均正确，不依赖随机选行。

3. line_no / idempotency_key 关系论证：
   - line_no 在 request 内唯一（复合 UNIQUE 含 tenant_id），但单独的 line_no 不是全局定位符；idempotency_key 把 request_id 与 line_no 编码进键字符串，租户内唯一，是 fact↔line 的天然共享定位符。
   - 一个 request_line 至多对应一个 reversal_fact：actual_costs 的 UNIQUE(tenant_id, idempotency_key) 与共享键规则保证（同键只能有一条 fact）；line.reversal_fact_id 回填为单值 FK，且 R16 延迟闭合触发器要求 fact 与 line 唯一同键，不可能指向多条。
   - 一个 reversal_fact 只属于一个 request_line：fact 的幂等键唯一，且即时/延迟触发器均按该键定位唯一 line；fact 不保存 line_id 外键，归属关系通过"同键 + reversal_request_id + reversal_of_id + project_id + 金额/数量"对齐证明，并在 COMMIT 时由 `fn_check_reversal_closure()` 再次读取持久化行确认。
   - 一个请求允许多个原事实（08 §3.8 多原事实冲正模型，按原事实 id 升序加锁）；同一请求重复引用同一原事实 → PD-14 OPEN。

4. 并发保护（锁对象、锁顺序、冲突后路径，全部给出实际 SQL）：

```sql
-- 步骤 A：按 original_fact_id 升序锁定原 normal 事实（多原事实时逐行加锁，全局统一锁顺序）
SELECT id, amount, qty, currency, project_id
  FROM public.actual_costs
 WHERE tenant_id = :tenant_id
   AND id = ANY(:original_fact_ids)
 ORDER BY id
 FOR UPDATE;

-- 步骤 B：锁内重算累计已冲正（不更新原事实任何列，reversed_amount 不落库）
SELECT COALESCE(SUM(ABS(amount)), 0), COALESCE(SUM(ABS(qty)), 0)
  FROM public.actual_costs
 WHERE tenant_id = :tenant_id
   AND reversal_of_id = :original_id;
-- 超额（本次 + 累计 > 原值）→ 整请求 RAISE EXCEPTION 回滚

-- 步骤 C：插入 line（行级幂等键冲突 → 23505，按幂等读取路径返回既有行）
INSERT INTO public.actual_cost_reversal_request_lines
  (tenant_id, project_id, request_id, line_no, original_fact_id,
   reversal_fact_id, idempotency_key, status, ...)
VALUES (...)
ON CONFLICT (tenant_id, idempotency_key) DO NOTHING;  -- 约束名在实施期由 Alembic 命名

-- 步骤 D：插入 reversal fact（与 line 同键；并发重复由 actual_costs UNIQUE 兜底）
INSERT INTO public.actual_costs (...)
VALUES (...)
ON CONFLICT (tenant_id, idempotency_key) DO NOTHING;

-- 步骤 E：幂等读取路径（冲突后读回既有事实，返回 200 语义而非报错）
SELECT id, amount, qty, status
  FROM public.actual_costs
 WHERE tenant_id = :tenant_id AND idempotency_key = :key;
```

   - 锁对象 = actual_costs 原事实**行锁**（不是请求锁、不是表锁）；锁顺序 = 原事实 id 升序，全系统一致，无死锁。
   - 两个并发冲正事务：前者持锁完成插入并提交；后者阻塞等待后在锁内重算累计，超额则回滚；若为同一请求的重复提交（同幂等键），步骤 C/D 的 23505 冲突走 DO NOTHING + 步骤 E 幂等读回。
   - EXISTS 预检（触发器内）只用于友好报错，**不承担**并发唯一性；并发正确性由两条 UNIQUE 约束独立保证，符合"不能只写事务内 FOR UPDATE"的要求。

**R14-B05：request_line 列级 UPDATE 授权（对象层）与触发器（行内不变量层）的职责分工**

业务上 request_line 一生只发生一次写变化：Step 2 以 `reversal_fact_id=NULL, status='pending'` 插入，Step 4 仅把 `reversal_fact_id` 从 NULL 回填为 fact 主键（并由触发器连带放行 status 推进）。其余关键关联列创建后即不可变。对象层用列级 GRANT 把可更新面收敛到最小，触发器再做行内不变量兜底，两层一致：

```sql
-- request_line 表：cp_app 业务写账号；cp_worker 不参与冲正编排，不给任何写权
REVOKE ALL ON public.actual_cost_reversal_request_lines FROM PUBLIC;
REVOKE ALL ON public.actual_cost_reversal_request_lines FROM cp_worker;
REVOKE ALL ON public.actual_cost_reversal_request_lines FROM cp_audit_ro;
GRANT SELECT, INSERT ON public.actual_cost_reversal_request_lines TO cp_app;
-- 列级 UPDATE：只授回填/状态推进实际需要的列；tenant_id/request_id/line_no/original_fact_id/
-- idempotency_key/project_id 不在授权列内，cp_app 即使绕过触发器也无法在对象层更新这些列。
-- （若 status 推进由独立 UPDATE 完成，则一并列入；若与回填同语句，则仅 reversal_fact_id 即可，
--  实施期以实际编排为准，二选一，不得扩大到关键关联列。）
GRANT UPDATE (reversal_fact_id, status)
  ON public.actual_cost_reversal_request_lines TO cp_app;
GRANT SELECT ON public.actual_cost_reversal_request_lines TO cp_audit_ro;
-- 不授 DELETE/REFERENCES/TRIGGER；owner=cp_migration 隐式持有，限维护窗口
```

| 保护层 | 职责 | 对关键关联列（tenant/request/line_no/original_fact/idempotency_key/project） |
|---|---|---|
| 对象层列级 GRANT | cp_app 仅能 UPDATE reversal_fact_id/status 两列 | 未授权列在权限检查阶段即被拒（SQLSTATE 42501） |
| 触发器 fn_check_reversal_line_alignment（R16 扩展） | 行内不变量：关键列 IS DISTINCT FROM 即拒、fact 指针一次性回填、四层对齐、金额/数量 ABS 一致 | 即使 owner/DEFINER 路径绕过列 GRANT，触发器仍二次拒绝 |
| 触发器 fn_check_reversal_line_status（R16 扩展） | 状态机；pending→completed 同语句禁止改金额/数量；终态冻结 | 同上 |
| 约束触发器 fn_check_reversal_closure（R16 新增） | COMMIT 时重新读取 line+fact，双向闭合 + 金额/数量 | 部分闭合事务整体回滚 |
| 唯一约束 | 并发唯一性 | 两条 UNIQUE(tenant_id,idempotency_key) 独立保证，EXISTS 不承担 |

> R16-B02：`reversal_amount / reversal_qty` **不在 cp_app 的 UPDATE 列授权内**，业务路径只能在 INSERT 时写入，之后由触发器冻结；cp_app 若尝试 `UPDATE ... SET reversal_amount=...` 会在对象层直接 42501。owner/迁移路径仍可能改列，因此触发器与延迟闭合仍必须保留。R16-B03 把 R14 的 9 参数扩展为 16 项成功条件（见 §6.5）。

**R14-B05：幂等冲突的参数一致性校验（同键不同参必须拒绝，不得静默返回旧数据）**

`ON CONFLICT DO NOTHING` 只保证不重复插入，不验证"冲突行的业务参数是否与本次请求一致"。相同 idempotency_key 但参数不同（重试请求被篡改、调用方复用了键）必须返回冲突语义，不能把既有事实当作本次结果静默返回。步骤 E 幂等读回后，应用层必须逐项比对下列 9 个参数，任一不一致即按冲突拒绝（建议 SQLSTATE 23505 之上抛业务冲突码，HTTP 409 语义）：

| # | 参数 | line 侧来源 | fact 侧来源 | 不一致处置 |
|---|---|---|---|---|
| 1 | request_id | line.request_id | fact.reversal_request_id | 拒绝（冲突） |
| 2 | line_no | line.line_no | 幂等键 `reversal:{request_id}:{line_no}` 解析 | 拒绝 |
| 3 | original_fact_id | line.original_fact_id | fact.reversal_of_id | 拒绝 |
| 4 | project_id | line.project_id | fact.project_id | 拒绝 |
| 5 | amount | 请求明细金额 | fact.amount（ABS 后比较，reversal 为负） | 拒绝 |
| 6 | qty | 请求明细数量 | fact.qty（ABS 后比较） | 拒绝 |
| 7 | idempotency_key | line.idempotency_key | fact.idempotency_key（同键才会冲突，仍显式比对） | 拒绝 |
| 8 | reversal_request_id | line.request_id（=请求主表 id） | fact.reversal_request_id | 拒绝 |
| 9 | reversal_of_id | line.original_fact_id | fact.reversal_of_id | 拒绝 |

**R16-B03：十六项幂等读回完整 SQL（在 R15-B05 九参数基础上补齐指针/状态/项目/方向）**

R14 的读回 SQL 没有读取 line.reversal_amount / line.reversal_qty，也没有绑定本次请求输入；R15 做了单条 SQL 绑定，但**仍未把 `line.reversal_fact_id = fact.id`、`line.status='completed'`、request/original 项目一致性纳入成功判定**。R16-B03 重写为 16 项条件，并由 `is_idempotent_success` 汇总；任何一项为假都必须 fail-closed（409），不得静默返回旧事实。R15 的字段对应表保留在下方，作为参数来源说明。

```sql
-- 本次请求输入参数（全部由服务端从已认证请求与上下文显式绑定，不在应用层"自行比对"）：
--   :tenant_id              服务端认证租户
--   :in_request_id          本次冲正请求 request_id
--   :in_line_no             本次明细行号
--   :in_original_fact_id    本次冲减的原 normal 事实 id
--   :in_project_id          本次请求项目
--   :in_amount              本次行级冲正金额（正数，与 line.reversal_amount 同口径）
--   :in_qty                 本次行级冲正数量（正数，与 line.reversal_qty 同口径）
--   :in_idempotency_key     'reversal:' || :in_request_id || ':' || :in_line_no（服务端生成）
--   :in_reversal_request_id = :in_request_id（事实侧字段）
--   :in_reversal_of_id      = :in_original_fact_id（事实侧字段）
WITH persisted AS (
  SELECT l.id                AS line_pk,
         l.request_id        AS line_request_id,
         l.line_no           AS line_line_no,
         l.original_fact_id  AS line_original_fact_id,
         l.project_id        AS line_project_id,
         l.idempotency_key   AS line_key,
         l.reversal_fact_id  AS line_reversal_fact_id,
         l.reversal_amount   AS line_amount,
         l.reversal_qty      AS line_qty,
         l.status            AS line_status,
         r.id                AS request_pk,
         r.project_id        AS request_project_id,
         o.id                AS original_pk,
         o.project_id        AS original_project_id,
         o.posting_type      AS original_posting_type,
         f.id                AS fact_id,
         f.project_id        AS fact_project_id,
         f.reversal_request_id,
         f.reversal_of_id,
         f.amount            AS fact_amount,
         f.qty               AS fact_qty,
         f.idempotency_key   AS fact_key,
         f.posting_type      AS fact_posting_type
    FROM public.actual_cost_reversal_request_lines l
    JOIN public.actual_cost_reversal_requests r
      ON r.tenant_id = l.tenant_id AND r.id = l.request_id
    LEFT JOIN public.actual_costs o
      ON o.tenant_id = l.tenant_id AND o.id = l.original_fact_id
    LEFT JOIN public.actual_costs f
      ON f.tenant_id = l.tenant_id
     AND f.idempotency_key = l.idempotency_key
     AND f.posting_type = 'reversal'
   WHERE l.tenant_id = :tenant_id
     AND l.idempotency_key = :in_idempotency_key
)
SELECT p.line_pk,
       p.fact_id,
       p.line_status,
       (p.line_pk IS NOT NULL) AS line_exists,
       (p.fact_id IS NOT NULL) AS fact_exists,
       (p.request_pk IS NOT NULL) AS request_exists,
       (p.original_pk IS NOT NULL) AS original_fact_exists,
       -- 1、2：line / fact 存在
       -- 3：line 必须是 completed
       (p.line_status = 'completed')                       AS line_is_completed,
       -- 4：line 指针必须等于 fact.id（R16-B01 核心条件）
       (p.line_reversal_fact_id = p.fact_id)               AS line_fact_pointer_eq,
       -- 5：request_id 三方一致（line / fact / 本次输入）
       (p.line_request_id = :in_request_id
        AND p.reversal_request_id = :in_reversal_request_id
        AND p.reversal_request_id = p.line_request_id)     AS eq_request_id,
       -- 6：line_no 一致
       (p.line_line_no = :in_line_no)                      AS eq_line_no,
       -- 7：original_fact_id 一致（line / fact / 本次输入）
       (p.line_original_fact_id = :in_original_fact_id
        AND p.reversal_of_id = :in_reversal_of_id
        AND p.reversal_of_id = p.line_original_fact_id)    AS eq_original_fact_id,
       -- 8：project_id 五方一致（line / request / original / fact / 本次输入）
       (p.line_project_id = :in_project_id
        AND p.request_project_id = :in_project_id
        AND p.original_project_id = :in_project_id
        AND p.fact_project_id = :in_project_id
        AND p.line_project_id = p.request_project_id
        AND p.line_project_id = p.original_project_id
        AND p.line_project_id = p.fact_project_id)         AS eq_project_id,
       -- 9、10：金额/数量一致（line / fact ABS / 本次输入；line 正数口径）
       (p.line_amount > 0
        AND p.line_amount = :in_amount
        AND ABS(p.fact_amount) = :in_amount
        AND ABS(p.fact_amount) = p.line_amount)             AS eq_amount,
       (p.line_qty > 0
        AND p.line_qty = :in_qty
        AND ABS(p.fact_qty) = :in_qty
        AND ABS(p.fact_qty) = p.line_qty)                   AS eq_qty,
       -- 11：idempotency_key 一致（line / fact / 本次输入）
       (p.line_key = :in_idempotency_key
        AND p.fact_key = :in_idempotency_key
        AND p.line_key = p.fact_key)                        AS eq_key,
       -- 12、13：事实侧 request / original 字段一致
       (p.reversal_request_id = :in_reversal_request_id)    AS eq_fact_reversal_request_id,
       (p.reversal_of_id = :in_reversal_of_id)              AS eq_fact_reversal_of_id,
       -- 14、15：事实方向为负 + ABS 一致
       (p.fact_amount < 0 AND ABS(p.fact_amount) = :in_amount) AS fact_amount_negative_abs,
       (p.fact_qty    < 0 AND ABS(p.fact_qty)    = :in_qty)    AS fact_qty_negative_abs,
       -- 16：posting_type = reversal；原事实必须为 normal
       (p.fact_posting_type = 'reversal')                   AS fact_is_reversal,
       (p.original_posting_type = 'normal')                 AS original_is_normal,
       -- 汇总：16 项成功条件 + 支撑条件全部为真；COALESCE 保证缺行/空值时为 false（fail-closed）
       COALESCE((p.line_pk IS NOT NULL
        AND p.fact_id IS NOT NULL
        AND p.request_pk IS NOT NULL
        AND p.original_pk IS NOT NULL
        AND p.line_status = 'completed'
        AND p.line_reversal_fact_id = p.fact_id
        AND p.line_request_id = :in_request_id
        AND p.reversal_request_id = :in_reversal_request_id
        AND p.reversal_request_id = p.line_request_id
        AND p.line_line_no = :in_line_no
        AND p.line_original_fact_id = :in_original_fact_id
        AND p.reversal_of_id = :in_reversal_of_id
        AND p.reversal_of_id = p.line_original_fact_id
        AND p.line_project_id = :in_project_id
        AND p.request_project_id = :in_project_id
        AND p.original_project_id = :in_project_id
        AND p.fact_project_id = :in_project_id
        AND p.line_project_id = p.request_project_id
        AND p.line_project_id = p.original_project_id
        AND p.line_project_id = p.fact_project_id
        AND p.line_amount > 0 AND p.line_amount = :in_amount
        AND ABS(p.fact_amount) = :in_amount
        AND ABS(p.fact_amount) = p.line_amount
        AND p.line_qty > 0 AND p.line_qty = :in_qty
        AND ABS(p.fact_qty) = :in_qty
        AND ABS(p.fact_qty) = p.line_qty
        AND p.line_key = :in_idempotency_key
        AND p.fact_key = :in_idempotency_key
        AND p.line_key = p.fact_key
        AND p.fact_amount < 0
        AND p.fact_qty < 0
        AND p.fact_posting_type = 'reversal'
        AND p.original_posting_type = 'normal'), false)    AS is_idempotent_success
  FROM persisted p;
```

判定规则（数据库返回后应用只做确定性分支，不再"自行比对"）：

1. `line_exists = false`：没有既有行。若本次 INSERT 已成功，应重读；否则说明插入失败，不得当作幂等成功。
2. `fact_exists = false`：存在既有 line 但缺 fact。只有 `line_status IN ('pending','cancelled','failed')` 且 `line_fact_pointer_eq` 为空时才可能是合法中间态；对于"已完成请求的幂等读回"必须 fail-closed 冲突，不继续写入。
3. **幂等成功必须 `is_idempotent_success = true`**，即同时满足 R16-B03 的 16 项：
   1. `line_exists`；
   2. `fact_exists`；
   3. `line_is_completed`；
   4. `line_fact_pointer_eq`（`line.reversal_fact_id = fact.id`）；
   5. `eq_request_id`（line/fact/本次输入）；
   6. `eq_line_no`；
   7. `eq_original_fact_id`（line/fact/本次输入）；
   8. `eq_project_id`（line/request/original/fact/本次输入）；
   9. `eq_amount`（line 正数 = 本次输入 = `ABS(fact.amount)`）；
   10. `eq_qty`（line 正数 = 本次输入 = `ABS(fact.qty)`）；
   11. `eq_key`（line/fact/本次输入）；
   12. `eq_fact_reversal_request_id`；
   13. `eq_fact_reversal_of_id`；
   14. `fact_amount_negative_abs`（<0 且 ABS 一致）；
   15. `fact_qty_negative_abs`（<0 且 ABS 一致）；
   16. `fact_is_reversal`；
   支撑条件：`request_exists`、`original_fact_exists`、`original_is_normal`。
4. 任一为假 → **409 冲突**，拒绝本次请求；不得覆盖既有 line/fact，不得静默返回旧结果，不得把 `pending + fact 已存在` 当作成功。单个布尔在缺行/空值时可能为 NULL，应用必须以 `IS TRUE` 判定（NULL 视为 false），不得把 NULL 当成功。
5. 并发唯一性仍只由 line 与 fact 各自的 `UNIQUE (tenant_id, idempotency_key)` 承担（23505），本 SQL 不承担并发互斥，只承担冲突后的参数一致性判定；`EXISTS` 预检查不得描述为并发保护。
6. 该 SQL 是**冲突后的读回判定**，不能替代首次事实创建时的触发器/延迟闭合；首次生成的一致性由 `fn_check_reversal_line_alignment` + `fn_check_reversal_closure` 保证。

原始 R14 的 9 参数表保留作为字段对应关系说明；R15 已更正为"必须绑定完整输入"，R16-B03 进一步把成功条件扩展为 16 项并要求 `is_idempotent_success` 汇总为真，任何单项为假都不得返回幂等成功。

并发职责边界：
1. **并发唯一性**只由 `UNIQUE (tenant_id, idempotency_key)`（line 与 fact 各一条）负责，SQLSTATE 23505 是唯一可靠的并发冲突信号。
2. **业务一致性**（四层对齐、关键列不可变、状态机、金额/数量 ABS、COMMIT 闭合）由即时触发器 + 延迟约束触发器负责。
3. **幂等返回与参数比对**由 R16-B03 的单条读回 SQL 负责：显式绑定本次全部输入 + 读取 line/fact/request/original 全字段 + 16 项布尔判定 + `is_idempotent_success`；不得退化为"应用层自行比对"。
4. 参数不一致 → 冲突拒绝，不覆盖、不静默返回。
5. 触发器内 EXISTS 预检查仅是串行友好报错，**不是**并发唯一性保障，不得在文档或实现中把它描述为并发保护。

5. 双向闭合证明（R16 最终态）：

```text
reversal_requests
  └── actual_cost_reversal_request_lines (request_id FK, UNIQUE(request_id,line_no), UNIQUE(idempotency_key))
        ├── original_fact：(tenant_id, original_fact_id) FK → actual_costs(tenant_id, id)
        └── reversal_fact：(tenant_id, reversal_fact_id) FK → actual_costs(tenant_id, id)，可空→回填
```

| 闭合条件 | 保证机制（R16 最终态） |
|---|---|
| tenant_id 四实体一致 | 复合 FK 均含 tenant_id；触发器按 NEW.tenant_id 同租户查询 |
| project_id 一致 | `fn_check_reversal_fact_project` + R16 即时对齐 + 延迟闭合五方一致 |
| request_id 一致 | INSERT/UPDATE 两分支均断言 fact.reversal_request_id = line.request_id；延迟闭合再次查询持久化行 |
| original_fact_id = reversal_of_id | 两分支均断言对齐；fact 侧复合 FK 保证原事实存在且同租户 |
| reversal_fact_id 双向回指 | line 回填 FK 指向 fact；延迟闭合要求 `line.reversal_fact_id = fact.id` 且 line.status='completed' |
| 一 line 一 fact / 一 fact 一 line | 共享键 + 双方 UNIQUE；延迟闭合按同键重新查询，两侧必须同时存在或同时不存在 |
| line_no / idempotency_key 无歧义 | 共享键 + 双方 UNIQUE；line_no 键内编码并做防御性格式断言 |
| 金额/数量一致 | 即时触发器与延迟闭合均校验 `ABS(fact.amount)=line.reversal_amount`、`ABS(fact.qty)=line.reversal_qty`；fact 为负、line 为正 |
| pending + fact 不得提交成功 | 延迟闭合：fact 存在时 line 必须 completed + 指针回填；否则 COMMIT 失败 |
| cancelled/failed 不得有 fact/指针 | 状态机即时校验 + 延迟闭合 |
| posting_type 正确 | fn_check_reversal_target：源 normal、目标 reversal、禁止冲正 reversal |
| currency 一致 | 08 §3.3 触发器同币种校验 |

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
| 2026-12-07 | P0-B Design Review Round 15 | 修复调拨表头第三项目越权（端点变更要求 OLD/NEW 双端授权 + 触发器独立判定）；SECURITY DEFINER 辅助函数增加调用者租户/项目范围校验与 fail-closed TRUE；调拨明细与库存流水提交边界双向闭合（延迟触发器 + 部分唯一索引 + 强制时序）；ActualCost 九参数幂等读回完整 SQL 与 request_line 状态机 | R15-I01/I02/I03/B05 | DESIGN_REVISED + NOT TESTED |
