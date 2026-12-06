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

**完整权限矩阵（逐表 × 逐角色 × 逐操作）**：

| 表 | 类别 | 角色 | SELECT | INSERT | UPDATE | DELETE |
|---|---|---|---|---|---|---|
| actual_costs | A | cp_app | ✓ | ✓ | 否 | 否 |
| actual_costs | A | cp_worker | ✓ | ✓ | 否 | 否 |
| actual_costs | A | cp_audit_ro | ✓ | 否 | 否 | 否 |
| actual_costs | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） |
| stock_moves | A | cp_app | ✓ | ✓ | 否 | 否 |
| stock_moves | A | cp_worker | ✓ | ✓ | 否 | 否 |
| stock_moves | A | cp_audit_ro | ✓ | 否 | 否 | 否 |
| stock_moves | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） |
| audit_logs | A | cp_app | ✓ | ✓ | 否 | 否 |
| audit_logs | A | cp_worker | ✓ | ✓ | 否 | 否 |
| audit_logs | A | cp_audit_ro | ✓ | 否 | 否 | 否 |
| audit_logs | A | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） |
| business_event_logs | B | cp_app | ✓ | ✓ | 否 | 否 |
| business_event_logs | B | cp_worker | ✓ | ✓ | ✓（仅白名单列） | 否 |
| business_event_logs | B | cp_audit_ro | ✓ | 否 | 否 | 否 |
| business_event_logs | B | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） |
| outbox_events | B | cp_app | ✓ | 否（投递由 Worker 写） | 否 | 否 |
| outbox_events | B | cp_worker | ✓ | ✓ | ✓（仅白名单列） | 否 |
| outbox_events | B | cp_audit_ro | ✓ | 否 | 否 | 否 |
| outbox_events | B | cp_migration | ✓ | ✓ | ✓ | ✓（维护窗口） |

> "✓"= 授予；"否"= 该角色对该表该操作**不授予**（REVOKE 表级权限或根本不 GRANT）。cp_migration 的 UPDATE/DELETE 仅限维护窗口（见 §5.1.3）。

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
GRANT UPDATE (status, retry_count, available_at) ON public.outbox_events TO cp_worker;
GRANT SELECT, INSERT ON public.business_event_logs TO cp_worker;
GRANT UPDATE (status, error_message, processed_at) ON public.business_event_logs TO cp_worker;
```

字段白名单：

| 表 | 允许 Worker 更新的字段 | 永久禁止修改的字段 |
|---|---|---|
| outbox_events | status、retry_count、available_at | event_type、aggregate_type、aggregate_id、payload、tenant_id、created_at、id |
| business_event_logs | status、error_message、processed_at | event_id、consumer、tenant_id、created_at、id |

触发器白名单（第二道防线，防止绕过列级权限的直连 SQL）：

```sql
CREATE OR REPLACE FUNCTION fn_check_outbox_status_update() RETURNS trigger AS $$
BEGIN
  IF NEW.event_type IS DISTINCT FROM OLD.event_type
     OR NEW.aggregate_type IS DISTINCT FROM OLD.aggregate_type
     OR NEW.aggregate_id IS DISTINCT FROM OLD.aggregate_id
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.payload IS DISTINCT FROM OLD.payload
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'outbox_events 事实字段禁止修改';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_outbox_status_update
  BEFORE UPDATE ON public.outbox_events FOR EACH ROW
  EXECUTE FUNCTION fn_check_outbox_status_update();

CREATE OR REPLACE FUNCTION fn_check_event_log_status_update() RETURNS trigger AS $$
BEGIN
  IF NEW.event_id IS DISTINCT FROM OLD.event_id
     OR NEW.consumer IS DISTINCT FROM OLD.consumer
     OR NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
     OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'business_event_logs 事实字段禁止修改';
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

非法转换（如 published→pending、processed→pending）由上述触发器 `RAISE EXCEPTION` 拒绝；状态转换校验在触发器内追加：

```sql
IF NOT (OLD.status = 'pending' AND NEW.status IN ('published','dead')) THEN
  RAISE EXCEPTION '非法 outbox 状态转换: % -> %', OLD.status, NEW.status;
END IF;
```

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

#### 6.6.4 库存调拨模型（Round 6 重建，R6-I01）

**方案比较**：

| 方案 | 说明 | 结论 |
|---|---|---|
| A：调拨单 + 关系型调拨明细 | `stock_transfers` + `stock_transfer_lines`，FK/CHECK/UNIQUE/触发器完整 | **采用**：数据库约束完整、可追溯、并发可控 |
| B：调拨单 + JSONB 明细 | 单表，明细存 JSONB | 拒绝：牺牲 FK/CHECK/行级校验 |
| C：无明细直接两条流水 | 调拨单直接挂两条流水 | 拒绝：无法支持多物料成对校验 |

**调拨单 `stock_transfers`（表类型：TENANT_LEVEL）**：

跨项目调拨时，调拨单**没有唯一归属项目**，不设归属 `project_id`；来源/目标项目由 `source_project_id` / `target_project_id` 表达。RLS：`tenant_id` 过滤 + 附加策略"用户可见其参与项目（source 或 target）的调拨单"。

| 字段 | 类型/NULL | 说明 |
|---|---|---|
| id | uuid NOT NULL | PK |
| tenant_id | uuid NOT NULL | 租户 |
| transfer_number | varchar NOT NULL | 同租户唯一（UNIQUE (tenant_id, transfer_number)） |
| status | varchar NOT NULL | draft/approved/executed/cancelled |
| source_warehouse_id | uuid NOT NULL | 来源仓库（FK warehouses） |
| target_warehouse_id | uuid NOT NULL | 目标仓库（FK warehouses） |
| source_project_id | uuid NOT NULL | 来源批次项目（FK projects） |
| target_project_id | uuid NOT NULL | 目标批次项目（FK projects） |
| approved_by / approved_at | uuid / timestamptz NULL | 审批（跨项目调拨必须审批） |
| executed_at | timestamptz NULL | 执行时间 |
| created_by / created_at / updated_at | - | 审计 |

**调拨明细 `stock_transfer_lines`（表类型：TENANT_LEVEL，行级项目由批次表达）**：

| 字段 | 类型/NULL | 说明 |
|---|---|---|
| id | uuid NOT NULL | PK |
| tenant_id | uuid NOT NULL | 租户 |
| transfer_id | uuid NOT NULL | FK → stock_transfers(tenant_id, id) |
| line_no | int NOT NULL | 行号（UNIQUE (tenant_id, transfer_id, line_no)） |
| source_batch_id | uuid NOT NULL | 来源批次（FK → stock_batches(tenant_id, id)） |
| target_batch_id | uuid NULL | 目标批次；执行时若不存在则由调拨自动创建 |
| material_id | uuid NOT NULL | 物料（FK → materials(tenant_id, id)） |
| quantity | numeric(18,4) NOT NULL | 调拨数量（>0） |
| unit_cost | numeric(18,4) NULL | 成本携带（来源批次成本快照；继承规则见 OPEN 决策） |
| source_line_id | varchar NULL | 幂等辅助（外部请求行 ID） |
| status | varchar NOT NULL | pending/executed/cancelled |

**来源/目标批次规则**：
- 来源批次必须存在（FK）。
- 目标批次：允许**调拨执行时自动创建**——继承来源批次物料、成本（unit_cost）、目标项目（target_project_id）；数量初始化为调拨数量；批次编号由 DocumentSequence 生成；并发唯一性由 `UNIQUE (tenant_id, target_project_id, warehouse_id, material_id, batch_no)` 保证；创建失败整笔回滚。
- 若目标批次已存在，必须同租户、同物料、同目标仓库、同目标项目。

**两条配对库存流水**：

| 流水 | move_type | batch_id | project_id | 关联字段 |
|---|---|---|---|
| 调拨出库 | transfer_out | source_batch_id | source_project_id | transfer_id、transfer_line_id、transfer_line_key='out' |
| 调拨入库 | transfer_in | target_batch_id | target_project_id | transfer_id、transfer_line_id、transfer_line_key='in' |

- 两条流水通过 `(transfer_id, transfer_line_id)` 关联；`UNIQUE (tenant_id, transfer_id, transfer_line_id, transfer_line_key)` 防止一条明细重复生成同类型流水。
- 成对保证：`UNIQUE (tenant_id, transfer_id, transfer_line_id)` 允许恰好 out/in 两行。
- 数量一致：触发器校验 out 流水 quantity = in 流水 quantity。
- 同一事务：调拨执行在单事务内插入明细状态（executed）+ 两条流水 + 批次数量增减；任一步失败整体回滚。
- 已执行调拨不得 UPDATE/DELETE 历史事实（stock_moves 不可变；stock_transfer_lines 执行后禁止修改数量/批次，触发器保护）。

**幂等**：流水幂等键 `(tenant_id, source_type='stock_transfer', source_id=transfer_id, source_line_id=transfer_line_id, move_type)`；同一调拨请求重复提交由 transfer_number + 状态机拒绝。

**成本规则**：
- 调拨本身**不产生项目成本**（不触发成本归集事件，不生成 ActualCost）。
- 库存价值随批次转移（unit_cost 继承），**库存价值转移 ≠ 成本费用归集**。
- 跨项目调拨是否涉及项目成本转移：**OPEN_BUSINESS_DECISION**（不得擅自决定）。

#### 6.6.5 数据库层实现（约束优先级：复合外键 → CHECK → 部分唯一索引 → 触发器）

复合外键：

```sql
-- 仓库与项目（项目仓）
CONSTRAINT fk_warehouses_project
  FOREIGN KEY (tenant_id, project_id) REFERENCES projects (tenant_id, project_id)
  -- 仅当 project_id NOT NULL 时生效（公司仓 NULL 不受此约束）

-- 领料行 → 批次（同租户、批次=仓库）
CONSTRAINT fk_issue_lines_batch
  FOREIGN KEY (tenant_id, batch_id) REFERENCES stock_batches (tenant_id, id)

-- 领料行 → 领料单（同租户）
CONSTRAINT fk_issue_lines_issue
  FOREIGN KEY (tenant_id, issue_id) REFERENCES material_issues (tenant_id, id)
```

触发器（复合外键无法表达的归属一致性）：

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

-- T3: 领料行批次归属（行级，不只看头表）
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

-- T4: 库存流水归属校验（普通流水 + 调拨配对流水完整校验）
CREATE OR REPLACE FUNCTION fn_check_move_project() RETURNS trigger AS $
DECLARE
  batch_project uuid; batch_wh uuid; batch_mat uuid;
  tr_status varchar; tr_src_wh uuid; tr_tgt_wh uuid; tr_src_proj uuid; tr_tgt_proj uuid;
  line_batch uuid; line_mat uuid; line_qty numeric; line_status varchar;
  pair_qty numeric;
BEGIN
  -- 普通流水：项目必须等于批次项目
  IF NEW.move_type NOT IN ('transfer_out','transfer_in') THEN
    SELECT project_id INTO batch_project FROM public.stock_batches
     WHERE id = NEW.batch_id AND tenant_id = NEW.tenant_id;
    IF batch_project IS NULL OR NEW.project_id <> batch_project THEN
      RAISE EXCEPTION '库存流水项目必须等于批次项目';
    END IF;
    RETURN NEW;
  END IF;

  -- 调拨流水：必须校验调拨单、调拨明细、批次与仓库、项目、成对
  IF NEW.transfer_id IS NULL OR NEW.transfer_line_id IS NULL THEN
    RAISE EXCEPTION '调拨流水必须携带 transfer_id 与 transfer_line_id';
  END IF;

  -- 调拨单已批准
  SELECT status, source_warehouse_id, target_warehouse_id, source_project_id, target_project_id
    INTO tr_status, tr_src_wh, tr_tgt_wh, tr_src_proj, tr_tgt_proj
    FROM public.stock_transfers
   WHERE id = NEW.transfer_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨单不存在或跨租户'; END IF;
  IF tr_status <> 'approved' THEN RAISE EXCEPTION '调拨单未批准，禁止执行'; END IF;

  -- 调拨明细属于该调拨单
  SELECT source_batch_id, material_id, quantity, status
    INTO line_batch, line_mat, line_qty, line_status
    FROM public.stock_transfer_lines
   WHERE id = NEW.transfer_line_id AND transfer_id = NEW.transfer_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '调拨明细不存在或不属于该调拨单'; END IF;
  IF line_status <> 'executed' THEN RAISE EXCEPTION '调拨明细未执行'; END IF;

  -- 批次与仓库、项目
  SELECT project_id, warehouse_id, material_id INTO batch_project, batch_wh, batch_mat
    FROM public.stock_batches WHERE id = NEW.batch_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '批次不存在或跨租户'; END IF;

  IF NEW.move_type = 'transfer_out' THEN
    IF NEW.batch_id <> line_batch THEN RAISE EXCEPTION '调拨出库必须对应来源批次'; END IF;
    IF batch_wh <> tr_src_wh THEN RAISE EXCEPTION '来源批次必须属于来源仓库'; END IF;
    IF NEW.project_id <> tr_src_proj OR batch_project <> tr_src_proj THEN
      RAISE EXCEPTION '调拨出库项目必须与来源项目一致';
    END IF;
  ELSE -- transfer_in
    IF NEW.batch_id IS DISTINCT FROM (SELECT target_batch_id FROM public.stock_transfer_lines WHERE id = NEW.transfer_line_id) THEN
      RAISE EXCEPTION '调拨入库必须对应目标批次';
    END IF;
    IF batch_wh <> tr_tgt_wh THEN RAISE EXCEPTION '目标批次必须属于目标仓库'; END IF;
    IF NEW.project_id <> tr_tgt_proj OR batch_project <> tr_tgt_proj THEN
      RAISE EXCEPTION '调拨入库项目必须与目标项目一致';
    END IF;
  END IF;

  -- 物料一致
  IF NEW.material_id IS DISTINCT FROM line_mat THEN RAISE EXCEPTION '流水物料必须与调拨明细一致'; END IF;

  -- 出入库数量一致：配对流水存在后校验
  SELECT quantity INTO pair_qty FROM public.stock_moves
   WHERE tenant_id = NEW.tenant_id AND transfer_id = NEW.transfer_id
     AND transfer_line_id = NEW.transfer_line_id
     AND move_type = CASE WHEN NEW.move_type = 'transfer_out' THEN 'transfer_in' ELSE 'transfer_out' END
     AND id <> NEW.id;
  IF pair_qty IS NOT NULL AND pair_qty <> NEW.quantity THEN
    RAISE EXCEPTION '调拨出库与入库数量必须一致';
  END IF;
  RETURN NEW;
END;
$ LANGUAGE plpgsql;
```

触发器并发与 TOCTOU 防护：
- 上述触发器在 **BEFORE INSERT OR UPDATE** 触发；读取关联记录时**不锁定**（只读校验）。
- 仓库项目归属变更的并发保护：`warehouses.project_id` 由 §5.4 防改写触发器禁止 UPDATE 修改（业务变更需停用仓库后走迁移流程）。
- 调拨出库超卖防护：调拨事务锁来源批次行（`SELECT ... FOR UPDATE`）后再扣减，避免并发重复出库。
- 死锁防护：所有库存事务按批次 id 升序加锁；调拨事务只锁来源批次，不锁目标批次写入顺序之外的行。

**调拨实体约束（R6-I01）**：

```sql
-- 调拨单
CONSTRAINT uq_stock_transfers_number UNIQUE (tenant_id, transfer_number);
CONSTRAINT fk_stock_transfers_src_wh
  FOREIGN KEY (tenant_id, source_warehouse_id) REFERENCES warehouses (tenant_id, id);
CONSTRAINT fk_stock_transfers_tgt_wh
  FOREIGN KEY (tenant_id, target_warehouse_id) REFERENCES warehouses (tenant_id, id);
CONSTRAINT fk_stock_transfers_src_proj
  FOREIGN KEY (tenant_id, source_project_id) REFERENCES projects (tenant_id, project_id);
CONSTRAINT fk_stock_transfers_tgt_proj
  FOREIGN KEY (tenant_id, target_project_id) REFERENCES projects (tenant_id, project_id);

-- 调拨明细
CONSTRAINT uq_stl_line UNIQUE (tenant_id, transfer_id, line_no);
CONSTRAINT fk_stl_transfer
  FOREIGN KEY (tenant_id, transfer_id) REFERENCES stock_transfers (tenant_id, id);
CONSTRAINT fk_stl_source_batch
  FOREIGN KEY (tenant_id, source_batch_id) REFERENCES stock_batches (tenant_id, id);
CONSTRAINT fk_stl_material
  FOREIGN KEY (tenant_id, material_id) REFERENCES materials (tenant_id, id);

-- 配对流水唯一性（一条明细恰好 out/in 两行）
CREATE UNIQUE INDEX uq_stock_moves_transfer_pair
  ON public.stock_moves (tenant_id, transfer_id, transfer_line_id, transfer_line_key);

-- 调拨流水禁止跨调拨单（transfer_line_id 已在触发器内校验属于 transfer_id）
```

调拨执行事务（并发与死锁）：
- 锁顺序：按来源批次 id 升序 `SELECT ... FOR UPDATE`；多个来源批次按 id 排序加锁，避免死锁。
- 事务内容：校验调拨单 approved → 锁来源批次 → 校验库存充足 → 扣减来源批次 → 创建/锁定目标批次 → 增加目标批次 → 插入两条配对流水 → 明细置 executed → 同事务提交。
- 任一失败整体回滚；Outbox 事件（若有）同事务写入，失败无孤立事件。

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
| stock_transfers | (tenant_id, source_warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfers | (tenant_id, target_warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfers | (tenant_id, source_project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| stock_transfers | (tenant_id, target_project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id) |
| stock_transfer_lines | (tenant_id, transfer_id) | stock_transfers | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_lines | (tenant_id, source_batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id) |
| stock_transfer_lines | (tenant_id, material_id) | materials | (tenant_id, id) | UNIQUE (tenant_id, id) |
| material_issue_lines | (tenant_id, issue_id) | material_issues | (tenant_id, id) | UNIQUE (tenant_id, id) |
| material_issue_lines | (tenant_id, batch_id) | stock_batches | (tenant_id, id) | UNIQUE (tenant_id, id) |
| material_issues | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| material_issues | (tenant_id, warehouse_id) | warehouses | (tenant_id, id) | UNIQUE (tenant_id, id) |
| warehouses | (tenant_id, project_id) | projects | (tenant_id, project_id) | UNIQUE (tenant_id, project_id)（项目仓时非空） |
| plant_hours | (tenant_id, project_id, wbs_id) | wbs | (tenant_id, project_id, id) | UNIQUE (tenant_id, project_id, id) |
| plant_hours | (tenant_id, plant_id) | plants | (tenant_id, id) | UNIQUE (tenant_id, id) |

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
