# P0-B 核心数据库实施范围矩阵

**任务编号：** CONSTRUCTION-AUDIT-RECON-001  
**校准日期：** 2026-12-07  
**依据：** `14_IMPLEMENTATION_BACKLOG.md`（CORE-04/06/07/08/09/10/11/12）、`04_DATABASE_DESIGN.md` §4/§5/§6.5、`05_DATA_DICTIONARY.md` §2/§3/§10  
**性质：** 范围建议；不执行 DDL，不代表开发授权

**技术决定同步（2026-12-07）：** 技术负责人已在唯一主决策文件 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 中对 GD-04、SCOPE-OPEN-01~05 作出正式技术决定（`TECHNICAL_DECISION_MADE`）：第一批冻结 9 张及迁移顺序、`supplier_id` P0 可空列不建 FK、`companies` 自读 RLS、`audit_logs.actor_id` 可空复合 FK + `ON DELETE SET NULL (actor_id)`、幂等记录 P0 不自动清理。项目负责人签署仍待定，SCOPE 项均未 CLOSED；本矩阵仅同步口径，不构成实施授权。

---

## CURRENT BASELINE UPDATE / 最终基线（2026-12-07）

**本轮修复前远程 main：** `f1d040d905d46064b07520f505c6667c45c695d7`（父 `f22f832`；38 / 134；Markdown 49、Python 31、TS/TSX 15）。本轮最终修复提交见 `git log -1`。

| 项 | 值 |
|---|---|
| 上一轮决策包基线 | `f22f8329316c9ed73e90e382f3cd58d9da280410`（37 / 133） |
| 本轮修复前远程 main | `f1d040d905d46064b07520f505c6667c45c695d7`（38 / 134） |
| 真实 PG 业务表 | 0（未改变） |
| Design Gate | `HOLD`（未 PASS） |
| B1/B2/B3 授权 | 均未授权 |

---

## 1. 范围结论

P0-B 数据库实施分为三批，**P0-B 业务表合计 17 张**：

| 批次 | 内容 | 表数 | 对应 Backlog |
|---|---|---:|---|
| 第一批 | 身份与组织核心（含项目群） | **9** | CORE-04、CORE-06、CORE-07 的表 |
| 第二批 | 审计、事件、编号、幂等基础设施 | **5** | CORE-09、CORE-10 |
| 第三批 | 附件元数据、导入任务与错误 | **3** | CORE-11、CORE-12 |
| 合计 | P0-B 业务表 | **17** | — |

**为什么是 9 张，而不是 7 或 8 张：**

1. `14_IMPLEMENTATION_BACKLOG.md` CORE-04 明确 6 张：`companies`、`users`、`roles`、`permissions`、`role_permissions`、`user_roles`。
2. CORE-06 明确 3 张：`projects`、`project_groups`、`project_teams`。
3. 6 + 3 = **9**；原审计建议的 8 张漏掉了 `project_groups`。
4. `project_groups` 不能省略：`projects.group_id` 的 FK-01 以 `project_groups (tenant_id, id)` 为目标唯一键；没有它，`projects` 无法按 04 设计建表。
5. `user_roles` 不能先于 `projects` / `project_teams`：它依赖指向 `projects` 的 `(tenant_id, project_id)` 复合外键（`user_roles` 自身外键）。有效项目成员关系的**数据库强制校验机制尚未最终确定**（D-10，须独立审议），不得据此推定具体触发器或外键形态。

**安全上下文对象不属于业务表：** `security.app_context_secrets`、`security.app_contexts` 及 `fn_context_open/close`、`fn_current_*` 属于 B1-02 安全基线迁移，不计入 17 张业务表。

---

## 2. 第一批：身份与组织核心（9 张）

### 2.1 迁移顺序

```text
1 companies
2 users
3 roles
4 permissions
5 role_permissions
6 project_groups
7 projects
8 project_teams
9 user_roles
```

顺序原因：

- `companies` 是租户根，最先建。
- `users` / `roles` 依赖 `companies`。
- `permissions` 是全局表，无租户依赖；`role_permissions` 依赖 `roles` + `permissions`。
- `project_groups` 依赖 `companies` + `users`。
- `projects` 依赖 `companies` + `project_groups` + `users`。
- `project_teams` 依赖 `projects` + `users`（**D-10 方案 A：`project_teams` 不设 `role_id`，不依赖 `roles`**；此前“依赖 `roles`”仅来自已撤销的 FK-05）。
- `user_roles` 依赖 `users` + `roles` + `projects` + `project_teams`（有效任职的数据库强制机制待独立审议，见 §2.3 第 3 条）。

### 2.2 范围矩阵

| 表名 | 所属模块 | 业务用途 | 目标唯一键 | 复合外键 | RLS | 迁移顺序 | 测试编号 |
|---|---|---|---:|---|---|---|---|
| `companies` | core | 租户根；`id = tenant_id` | `PRIMARY KEY (id)`；`UNIQUE (name)`、`UNIQUE (tax_no)`（按 05） | 无（自身即租户根） | **是**：TENANT_ROOT 自读策略（`id = fn_current_tenant_id()`）；`cp_app` 无 INSERT/UPDATE/DELETE | 1 | T-01、T-12、T-404 |
| `users` | core | 内部用户；P0 仅 `internal`，无 `supplier_id` | `UNIQUE (tenant_id, id)`、`UNIQUE (tenant_id, email)` | `(tenant_id) → companies(id)` | **是**：租户级 | 2 | T-01、T-05、T-07、T-10 |
| `roles` | core | 角色定义；`scope_type=company/project`（supplier P3） | `UNIQUE (tenant_id, id)`、`UNIQUE (tenant_id, code)` | `(tenant_id) → companies(id)` | **是**：租户级 | 3 | T-07、T-10 |
| `permissions` | core | 全局原子权限点（168 个） | `PRIMARY KEY (id)`、`UNIQUE (code)` | 无（GLOBAL_REFERENCE） | **否**：全局只读；`cp_app` 仅 SELECT，写入仅迁移/管理员 | 4 | T-07、T-12 |
| `role_permissions` | core | 角色-权限映射 | `PRIMARY KEY (tenant_id, role_id, permission_id)` | `(tenant_id, role_id) → roles(tenant_id, id)`；`permission_id → permissions(id)` | **是**：租户级 | 5 | T-07、T-13 |
| `project_groups` | core | 项目群；MVP 保留实体，不做跨项目 CPM | `UNIQUE (tenant_id, id)`、`UNIQUE (tenant_id, code)` | `(tenant_id) → companies(id)`；`(tenant_id, manager_id) → users(tenant_id, id)` | **是**：租户级 | 6 | T-01、T-05、T-06 |
| `projects` | core | 项目主数据与统一项目身份 | `PRIMARY KEY (id)`、`UNIQUE (tenant_id, id)`、`UNIQUE (tenant_id, project_id)`、`UNIQUE (tenant_id, code)` | `(tenant_id, group_id) → project_groups(tenant_id, id)`；`(tenant_id, project_manager_id) → users(tenant_id, id)` | **是**：项目级 | 7 | T-02、T-06、T-14 |
| `project_teams` | core | 项目成员任职历史；离项不删除；**不含 `role_id`**（D-10 方案 A，2026-12-13） | `UNIQUE (tenant_id, id)`；部分唯一 `(tenant_id, project_id, user_id) WHERE left_at IS NULL` | `(tenant_id, project_id) → projects(tenant_id, project_id)`；`(tenant_id, user_id) → users(tenant_id, id)`（**无 `project_teams → roles` 外键**；原 FK-05 `(tenant_id, role_id) → roles(tenant_id, id)` 已撤销，编号不复用） | **是**：项目级 | 8 | T-06、T-25、T-26 |
| `user_roles` | core | 角色授权记录；项目角色只对有效任职生效 | `UNIQUE (tenant_id, id)`；`UNIQUE NULLS NOT DISTINCT (tenant_id, user_id, role_id, project_id, supplier_id)` | `(tenant_id, user_id) → users`；`(tenant_id, role_id) → roles`；`(tenant_id, project_id) → projects`；`supplier_id` P0 不建 FK（P3） | **是**：租户级 + 项目级（公司角色 `project_id NULL`） | 9 | T-07、T-25、T-26、T-27 |

### 2.3 关键约束说明

1. **复合外键目标键必须先建**：`UNIQUE (tenant_id, id)` 等键必须与 FK 在同一次迁移中先创建，不能只建单列 PK。
2. **`projects.project_id` 是生成列**：`GENERATED ALWAYS AS (id) STORED`，并建 `UNIQUE (tenant_id, project_id)`，供 WBS 等后续复合外键引用。
3. **`user_roles` 有效任职校验机制（未决定）**：`trg_user_roles_active_membership` 与 `trg_pt_leave_revoke` 仅为 **05 §3.6.1 的设计意图**，**未创建、未验证、未授权**；D-10 已明确该数据库强制机制须**独立审议**，结论未定。在机制决定前，不得将其描述为已实现，也不得据此创建新的外键、触发器或替代字段。
4. **RLS 必须新建，不能假定已存在**：`04_DATABASE_DESIGN.md` 自身指出，当前设计文档中 `ENABLE ROW LEVEL SECURITY` 的业务表只有 `users` 与调拨三表；本批 9 张表的策略与 `FORCE RLS` 都要在迁移中显式创建。
5. **`user_roles.supplier_id`**：P0 仅建可空列、不建 FK；P3 建 `suppliers` 后再补 `(tenant_id, supplier_id)` FK。**技术决定（2026-12-07）已作出：保留可空列、不建 FK、P3 补 FK；项目负责人签署待定，非 CLOSED。**
6. **`companies` 的 RLS**：**技术决定（2026-12-07）为 TENANT_ROOT 自读策略**，不使用 `tenant_id` 复合策略；无有效上下文 0 行、跨租户 0 行；`cp_app` 不允许写公司主数据，公司主数据仅由受控迁移角色或受控管理员维护。项目负责人签署待定。

---

## 3. 第二批：审计/事件/编号/幂等（5 张）

| 表名 | 所属模块 | 业务用途 | 目标唯一键 | 复合外键 | RLS | 迁移顺序 | 测试编号 |
|---|---|---|---:|---|---|---|---|
| `audit_logs` | core | 不可变操作审计；只追加 | `PRIMARY KEY (id)`；索引 `(tenant_id, occurred_at)`、`(entity_type, entity_id)`、`(actor_id, occurred_at)` | 设计未列强制复合 FK；`actor_id` 可空 | **是**：租户级；`cp_app` 无 UPDATE/DELETE | 10 | T-28、T-64 |
| `outbox_events` | core | 事务内事件；Worker 领取/重试/死信 | `PRIMARY KEY (id)`；状态/可用时间索引 | 无（按 aggregate 逻辑关联） | **是**：租户级；`cp_worker` 仅状态列 UPDATE | 11 | T-29、T-37、T-47、T-48、T-65~T-72、T-102 |
| `business_event_logs` | core | 事件消费日志/幂等 | `PRIMARY KEY (id)`；`UNIQUE (tenant_id, event_id)`（按 05） | 无 | **是**：租户级；`cp_worker` 仅状态字段 | 12 | T-29、T-37、T-47、T-55 |
| `document_sequences` | core | 单据编号序列；并发唯一 | `UNIQUE NULLS NOT DISTINCT (tenant_id, doc_type, period, project_id)`（按 05） | `(tenant_id, project_id) → projects`（项目级编号时） | **是**：租户/项目级 | 13 | T-15 |
| `idempotency_records` | core | 请求幂等记录；防重复提交 | `UNIQUE (tenant_id, idempotency_key)` | 无 | **是**：租户级 | 14 | **新增 P0-CORE-10 用例（当前测试计划无独立 T 编号，OPEN）** |

**为什么放第二批：**

- 它们依赖第一批的 `users`/`projects`/租户上下文，但不反过来阻塞身份表迁移。
- `audit_logs`/`outbox_events` 的不可变权限与状态白名单需要 RLS/角色（B1-04）先就绪。
- 放入第一批会把“身份可登录”与“事件可消费”耦合在同一次迁移，增加回滚风险。

---

## 4. 第三批：附件与导入（3 张）

| 表名 | 所属模块 | 业务用途 | 目标唯一键 | 复合外键 | RLS | 迁移顺序 | 测试编号 |
|---|---|---|---:|---|---|---|---|
| `attachments` | core | 附件元数据；文件体在本地卷/MinIO | `PRIMARY KEY (id)`；`UNIQUE (tenant_id, bucket, object_key)`（按 05 语义） | `(tenant_id, uploaded_by) → users` | **是**：租户级；内容访问需授权 | 15 | P0-A 路径穿越 11 用例 + **新增附件授权用例（OPEN）** |
| `import_jobs` | core | 导入任务；上传→校验→确认 | `PRIMARY KEY (id)`；状态索引 | `(tenant_id, created_by) → users`；`project_id` 可空 → projects | **是**：租户/项目级 | 16 | **新增两阶段导入用例（OPEN）** |
| `import_errors` | core | 导入行级错误 | `PRIMARY KEY (id)`；`(job_id, row_no)` 索引 | `(tenant_id, job_id) → import_jobs` | **是**：随任务租户级 | 17 | **新增行级错误用例（OPEN）** |

**为什么放第三批：**

- CORE-11 依赖 CORE-09（审计/事件）；CORE-12 依赖已冻结的 `StorageInterface`。
- 附件/导入不参与“公司-项目-成员-角色”最小闭环，延后不阻塞 P0 退出。

---

## 5. 暂不进入 P0-B 第一批的表

| 表/域 | 原因 | 进入时点 |
|---|---|---|
| `wbs`、`tasks`、`task_links`、`plan_baselines`、`baseline_items` | P1 进度域 | P1-PRG-* |
| `weekly_commits`、`progress_reports`、`resource_demands` | P1 进度域 | P1-PRG-* |
| `cost_categories`、`norm_items`、`boq_items`、`budgets`、`actual_costs`、`earned_values` | P2 成本域 | P2-COST-* |
| `period_closes`、`cash_flow_plans`、`payment_records`、`change_orders` | P2 成本/财务域 | P2 |
| `suppliers`、`purchase_*`、`inquiries`、`contracts` | P3 采购域；P0 不建供应商主体 | P3 |
| `materials`、`warehouses`、`stock_*`、`material_issues`、`stock_transfers` | P3 物料/库存域；PD-15 技术决定已作出（项目级 RLS），项目负责人签署待定；不授权库存/调拨实施 | P3 |
| `plants`、`plant_hours`、`delivery_bookings`、`camps`、`site_workers`、`site_diaries` | P4 后勤域 | P4 |
| `notices`、`notifications`、`approval_instances`、`approval_records` | 非 P0 Backlog；依赖通知/审批框架 | P1/P2 |
| `security.app_context_secrets`、`security.app_contexts` | 安全基础设施对象，不计业务表 | B1-02 |

**明确禁止：** 为“凑齐 17 张”把 P1-P4 表塞进 P0；也禁止为“简化”删掉 `project_groups` 或 `user_roles`。

---

## 6. 安全上下文对象（B1-02，非业务表）

| 对象 | 用途 | 依赖 | 测试编号 |
|---|---|---|---|
| `security.app_context_secrets` | 引导密钥登记；仅服务端持有 | `pgcrypto`；`cp_migration` owner | T-404、T-405、T-414、T-415 |
| `security.app_contexts` | 事务绑定 token 登记（`backend_pid + xact_id + session_user + expires_at`） | 上述密钥表 | T-406~T-413 |
| `public.fn_context_open/close` | 开启/关闭上下文 | 登记表 + 密钥 | T-404、T-410~T-413 |
| `security.fn_current_*` | 五个授权入口（tenant/project/role/admin/scope） | `fn_current_context` | T-404~T-408 |
| `fn_transfer_has_completed_execution` 等 DEFINER 函数 | fail-closed 事实探测防护 | 上下文 | T-409、T-414~T-418 |

---

## 7. 验收标准（第一批）

1. `alembic upgrade head` 在空 PostgreSQL 16 成功，`downgrade base` 成功。
2. `\dt` 显示 9 张表；`pg_constraint` 显示本批**有效**复合外键与目标唯一键（**FK-05 已撤销（D-10），不计入**）。
3. `projects.project_id` 恒等于 `id`；`UNIQUE (tenant_id, project_id)` 存在。
4. `user_roles` 有效任职的数据库强制机制：**验收条款待机制独立审议决定后定义**；当前不得声明已验证或已实现。
5. `project_teams.left_at` 置位后对应项目角色失效的行为验收，同样待第 4 条机制决定后定义。
6. RLS：无上下文 SELECT 0 行；伪造 `app.*` GUC 无效；跨租户/跨项目写入被拒。
7. `cp_app` 对 `companies`/`permissions` 无写权限；`cp_admin` 无业务 DML。
8. 至少 T-01~T-15、T-25~T-27、T-404~T-413 中与第一批相关的用例真实通过。
9. 测试输出归档，记录执行日期、Git SHA、命令、通过/失败/跳过数量。

---

## 8. SCOPE 技术决定与签署状态（2026-12-07）

> 以下 5 项均已由技术负责人作出正式技术决定（`TECHNICAL_DECISION_MADE`）；项目负责人签署待定，**均未 CLOSED**。表名、数量、顺序与 GD-04 完全一致。

| 编号 | 事项 | 技术决定（2026-12-07） | 项目负责人签署 | 是否阻塞 B1 |
|---|---|---|---|---|
| SCOPE-OPEN-01 | `user_roles.supplier_id` 是否在 P0 建可空列 | 保留可空列、不建 FK；唯一键五列含 `supplier_id`，`NULLS NOT DISTINCT`；P3 补 `(tenant_id, supplier_id)` FK | 待签署；非 CLOSED | 是 |
| SCOPE-OPEN-02 | `companies` 的 RLS 是否采用自读策略 | 采用租户根自读策略；无上下文/跨租户 0 行；`cp_app` 无 `INSERT/UPDATE/DELETE` | 待签署；非 CLOSED | 是 |
| SCOPE-OPEN-03 | `audit_logs.actor_id` 是否加 `(tenant_id, actor_id)` FK | 加可空复合 FK `(tenant_id, actor_id) → users(tenant_id, id)`，`ON DELETE SET NULL (actor_id)`；`tenant_id` NOT NULL；系统操作 `actor_id` 可为 NULL；不级联删除审计记录；真实 PG16 必须验证 | 待签署；非 CLOSED | 否（B2） |
| SCOPE-OPEN-04 | `idempotency_records` 的 TTL/归档策略 | P0 不自动清理；P1 前确定 TTL、归档、清理和保留策略；生产清理机制启用前完成验证 | 待签署；非 CLOSED | 否（B2） |
| SCOPE-OPEN-05 | 第一批 9 张表是否正式冻结 | 冻结 9 张及迁移顺序：companies → users → roles → permissions → role_permissions → project_groups → projects → project_teams → user_roles | 待签署；非 CLOSED | 是 |

**当前状态说明（2026-12-13，上表为 2026-12-07 历史时点）：** 项目负责人已批准 SCOPE-OPEN-01、SCOPE-OPEN-02、SCOPE-OPEN-05（05 为**有条件批准**）与 PD-15，**签署凭证 `PENDING`，均未 CLOSED**；SCOPE-OPEN-03、SCOPE-OPEN-04 仍为签署待定。其中 SCOPE-OPEN-05 的实际冻结边界**仅为首批 9 张表的名称、数量与迁移顺序**，**不冻结**字段、主键、外键、索引、触发器与约束细节，并明确排除 `project_teams.role_id` 与 FK-05；有效成员关系数据库强制机制仍须独立审议。本矩阵未把任何字段、外键或约束细节写成已冻结，也不构成 DDL、ORM 或 B1/B2/B3 实施授权。

---

## 9. 结论

- 第一批迁移范围：**9 张身份与组织核心表**，不是 7 张或 8 张。
- 第二批：**5 张审计/事件/编号/幂等表**。
- 第三批：**3 张附件/导入表**。
- P0-B 业务表合计：**17 张**。
- 该范围与 14 Backlog 的 CORE-04/06/09/10/11/12 对齐，并补齐了原审计遗漏的 `project_groups`。
- **技术决定状态（2026-12-07 历史技术决定）：** 第一批 9 张及其顺序已由技术负责人批准冻结；**该时点** SCOPE-OPEN-01~05 均已作出技术决定，但项目负责人签署待定、均未 CLOSED。此句为 2026-12-07 历史技术决定状态的记录，不代表当前负责人签署状态。
- 范围冻结的签署与实施授权仍待完成；Design Gate 仍为 `HOLD`，B1/B2/B3 仍为 `NOT AUTHORIZED`。范围技术决定不等于实施授权，范围冻结签署前不得开始 P0-B 迁移；Design Gate 通过前，不得开始任何 P0-B 编码。

**2026-12-13 当前状态摘要（替代上述历史句作为当前结论）：**

| 项目 | 当前状态 |
|---|---|
| SCOPE-OPEN-01、SCOPE-OPEN-02 | 项目负责人已批准（2026-12-13），**签署凭证 `PENDING`**，**非 CLOSED** |
| SCOPE-OPEN-05 | 项目负责人**有条件批准**（2026-12-13），仅冻结首批 9 张表的**名称、数量与迁移顺序**，不冻结字段/主键/外键/索引/触发器/约束细节，并排除 `project_teams.role_id` 与 FK-05；**签署凭证 `PENDING`**，**非 CLOSED** |
| SCOPE-OPEN-03、SCOPE-OPEN-04 | 项目负责人签署待定，**非 CLOSED** |
| PD-15 | **独立议题**（不属于 SCOPE-OPEN-01/02/05）；项目负责人已批准（2026-12-13），**签署凭证 `PENDING`**，**非 CLOSED** |
| GD-04 | 仅技术决定（2026-12-07），**项目负责人决定仍 `待填写`**；本矩阵未将 GD-04 写成已获负责人批准 |

- 首批 9 张表的名称、数量与迁移顺序不因上述批准而改变。
- 以上任何批准均**不代表** DDL、ORM、B1/B2/B3 实施授权，也不自动关闭任何 SCOPE 项。
