# Construction 下一阶段实施建议

**审计任务编号：** CONSTRUCTION-FULL-AUDIT-001  
**审计日期：** 2026-12-07  
**基线：** 本地 `b998785` / 远程 `10b0a83`  
**性质：** 建议书，不修改任何项目文件，不代表已获实施授权

---

## CURRENT BASELINE UPDATE / 最终基线（2026-12-07）

| 项 | 值 |
|---|---|
| 本轮修复前远程 `main` | `f1d040d905d46064b07520f505c6667c45c695d7` |
| 上一轮决策包基线 | `f22f832`（37 / 133） |
| f1d040d 的直接父提交 | `f22f832` |
| 提交总数 / 受控文件 | 38 / 134（Markdown 49、Python 31、TS/TSX 15） |
| 时点链 | `10b0a83` → `0d7ba5d` → `82a4598` → `f22f832` → `f1d040d` → 本轮修复提交 |
| 本轮最终修复提交 | 见 `git log -1` |

> 本文件中的“当前”若与本节不一致，以本节为准；历史 SHA 保留。

---

## POST-AUDIT UPDATE / 发布后状态校准（2026-12-07）

> 本节为报告发布后的状态校准，原建议正文保留；涉及实施范围的数量与清单以本节及 `P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` 为准。

- 原审计时点远程 HEAD 为 `10b0a83`；首次发布后校准提交时远程 HEAD 为 `0d7ba5d`；决策包提交时为 `f22f832`；本轮修复前为 `f1d040d`，R16 已进入远程 main。
- P1-10（未推送）已 **CLOSED**；N-01 已 **CLOSED**；N-02 已 **SUPERSEDED**。
- P0-01 **仍 OPEN**：Design Gate 仍未 PASS，负责人审查仍是启动 P0-B 实施的前置条件。
- **实施范围校准：** 原文 B1-03 标题“7 张表”、正文“8 张表”、P0-02 验收“7 张表”、交付物“8 张表”相互不一致。经核对 04/05/14，第一批迁移应为 **9 张身份与组织核心表**（含此前遗漏的 `project_groups`）：
  `companies`、`users`、`roles`、`permissions`、`role_permissions`、`project_groups`、`projects`、`project_teams`、`user_roles`。
  审计/事件/编号/幂等基础设施 5 张表放入第二批；附件与导入 3 张表放入第三批。P0-B 业务表合计 17 张。
- 远程 GitHub Actions：`gh run list -R bartluo/construction` 返回空数组，说明当前**没有任何远程工作流运行记录**，不能视为 CI 通过。

---

## 1. 当前阶段判断

| 层面 | 判断 | 依据 |
|---|---|---|
| 需求/架构 | 设计基本完成 | 16 份基线文档 + 12 ADR |
| P0-A 基础设施 | 已实现并测试 | 28 个测试通过、5 容器运行 |
| P0-B 数据库/安全设计 | 修订完成但 **Gate 未通过** | R16 pending；R15 曾判 INCOMPLETE；448 测试未执行 |
| P0-B 实施 | **未开始** | 0 ORM、0 迁移、0 表 |
| P1-P4 业务 | **未开始** | 0 业务代码 |

**结论：项目既不应继续增加纯文档轮次，也不应在未获授权时直接编码。正确动作是：先由负责人完成 Design Gate 书面审议，明确范围并签发独立 B1 实施授权，同时关闭 B1 前置条件；在此之前只允许审计、复核和文档修正。**

---

## 2. 是否应该进入实际编码？

**当前不应该。当前没有任何 B1/B2/B3 实施授权，Design Gate 仍为 `PENDING_OWNER_REVIEW`。**

- **只有在负责人书面 Gate 结论 + 独立 B1 实施授权 + B-02~B-08 前置确认后**，才允许开始 B1 的数据库安全基础设施与第一批 9 张表。
- **当前不允许**：B1/B2/B3 任何编码；P1-P4 任何业务功能；任何业务表 DDL/DML。
- **当前允许**：审计、复核、文档修正；起草前置方案（不得执行数据库角色创建、建表或迁移）。
- **不可以做**：再增加一轮纯文档修订而不产出可执行方案；绕过 Design Gate 直接做业务；用 Mock 代替真实 PG 验证 RLS/成本/库存。

理由：

1. 设计已经足够细，继续“纸上打磨”的边际收益下降。
2. 但设计从未在真实 PG 编译/执行，直接写业务代码会把未验证的约束缺陷放大。
3. P0-B 是地基，地基不闭环，P1-P4 必然返工。

---

## 2.1 当前授权状态（统一口径）

| 阶段 | Design Gate | 实施授权 | 状态 |
|---|---|---|---|
| B1 安全基础设施 + 第一批 9 表 | `PENDING_OWNER_REVIEW` | 未签发 | **NOT AUTHORIZED** |
| B2 P0 核心功能 | 未审议 | 未签发 | **NOT AUTHORIZED** |
| B3 P1 纵向切片 | 未审议 | 未签发 | **NOT AUTHORIZED** |

Gate PASS 不自动等于实施授权；每一阶段都必须单独签发授权记录。

---

## 3. 下一阶段目标（P0-B Implementation，分三个子阶段）

### 阶段 B1：设计门禁关闭 + 可执行数据库基线（最高优先级）

**目标：** 让 04/05 从“逻辑设计”变成“可在空库执行的迁移”。

**任务与顺序：**

1. **B1-01 负责人审查 R16 并推送**
   - 审查 R16-I01/B01/B02/B03。
   - 通过后 `git push origin main`，使远程 main = 本地 HEAD。
   - 产出：Design Gate 结论（PASS/HOLD）、远程基线 SHA。
   - 验收：远程 main 包含 `b998785`（或其后继）；工作区 clean。

2. **B1-02 建立真实 PostgreSQL 安全基线**
   - 创建数据库角色：`cp_migration`、`cp_app`、`cp_worker`、`cp_audit_ro`、`cp_admin`。
   - 安装 `pgcrypto` 到 `security` schema。
   - 创建 `security.app_context_secrets`、`security.app_contexts` 与索引。
   - 创建 `fn_context_open/close`、`fn_current_*`、`fn_context_token`、`fn_current_context`。
   - 产出：`alembic/versions/0001_security_context.py`（或等价迁移）。
   - 验收：空库 `upgrade head` 成功；`cp_app` 无 registry 表权限；`fn_context_open` 错误密钥被拒；token 跨事务失效。

3. **B1-03 核心 9 张身份与组织表迁移**
   - 迁移顺序：`companies` → `users` → `roles` → `permissions` → `role_permissions` → `project_groups` → `projects` → `project_teams` → `user_roles`。
   - 说明：`project_groups` 不能省略，因为 `projects.group_id` 的复合外键依赖其 `(tenant_id, id)` 唯一键；`user_roles` 依赖 `projects`、`project_teams` 与有效任职触发器，必须最后建。
   - 先建目标唯一键，再建复合外键；`projects.project_id` 生成列；`user_roles` 的 `supplier_id` P0 仅建可空列、不建 FK（P3 再补）。
   - 审计/事件/编号/幂等 5 张表（`audit_logs`、`outbox_events`、`business_event_logs`、`document_sequences`、`idempotency_records`）不进入 B1-03，放在 B2 迁移。
   - 产出：`0002_core_identity.py`。
   - 验收：`alembic upgrade head` / `downgrade` 成功；跨租户插入被复合 FK 拒绝；9 张表均存在。

4. **B1-04 启用 RLS 与权限矩阵**
   - `FORCE ROW LEVEL SECURITY`；四命令策略；失败关闭。
   - `cp_app/cp_worker` 表级/列级 GRANT；`cp_admin` 无业务 DML；PUBLIC 无权限。
   - 产出：`0003_core_rls.py`。
   - 验收：无上下文查询 0 行；伪造 `app.*` GUC 无效；跨项目访问被拒（T-01~T-12 子集）。

5. **B1-05 建立 P0 测试基线**
   - 把测试计划中 P0 相关用例（T-01~T-15、T-404~T-418 等）转为 pytest。
   - 产出：`tests/test_rls_context.py`、`tests/test_core_constraints.py`。
   - 验收：在真实 PG 16 上执行，输出可追溯。

**B1 退出条件：**

- Design Gate PASS 且远程可审查。
- 空库可一键迁移到核心表 + RLS + 上下文。
- 至少 30 条真实 PG 用例通过（不是 448 条全做完）。
- 无任何 Mock 替代 RLS/FK/上下文测试。

---

### 阶段 B2：P0-B 核心模块闭环

**目标：** 完成 P0 退出条件：公司-项目-成员-角色链路可用，越权被拒，审计可追踪。

**任务与顺序：**

1. 认证：JWT Access/Refresh、邮箱验证码、限流、登出/撤销（CORE-05）。
2. 项目/项目群/成员/任职历史（CORE-06）。
3. 权限点种子数据 + 角色初始化 + 授权检查（CORE-07）。
4. 审计日志 + Outbox 骨架 + 幂等记录 + 单据编号（CORE-09/10）。
5. 导入框架骨架（CORE-11）。
6. 附件元数据表（CORE-12 剩余部分）。
7. 前端登录、项目切换、成员/角色管理页面（最小可用）。

**B2 验收：**

- 新用户可登录、刷新、退出；失效 Token 被拒。
- 公司/项目/成员/角色可通过 API 管理。
- 12 类角色越权测试真实通过。
- 跨租户/跨项目/供应商越权被拒并写审计。
- RLS 在真实 PG 通过。
- Outbox 事件同事务提交、幂等消费。
- Docker Compose 可启动全栈。
- CI 自动执行后端/前端/迁移检查。

---

### 阶段 B3：进入 P1 的前置校验（不实现 P1 业务）

**目标：** 证明 P0 地基能承载 P1，不急着写 WBS/CPM。

**任务：**

- 用 1 个最小纵向切片验证：项目 → WBS 表 → 任务表 → 项目隔离 → 审计 → 事件。
- 只允许建 `wbs`/`tasks` 两张表与最小 API，不做 CPM、不做甘特、不做周计划。
- 产出：迁移 + 隔离测试 + 事件测试。

**B3 退出条件：**

- 纵向切片真实通过。
- 证明新增模块不会破坏 P0 的 RLS/审计/事件机制。
- 然后才授权 P1 全量开发。

---

## 4. 前置依赖

| 任务 | 前置 |
|---|---|
| B1-01 | 无 |
| B1-02 | B1-01；`pgcrypto` 可用；secret 方案确认 |
| B1-03 | B1-02；04/05 字段冻结 |
| B1-04 | B1-02/B1-03；第一批 9 表 RLS 策略（不依赖 PD-15） |
| B1-05 | B1-02~B1-04 |
| B2 认证 | B1-05 |
| B2 项目/成员/角色 | 认证 |
| B2 审计/Outbox | B1-03/B1-04 |
| B3 纵向切片 | B2 验收 |

---

## 5. 具体交付物

| 子阶段 | 交付物 |
|---|---|
| B1 | Design Gate 记录；远程 main 更新；`alembic/versions/0001-0003`；`security` schema；核心 9 表；RLS 策略；`tests/test_rls_context.py`；测试报告 |
| B2 | `app/modules/core/{models,schemas,services,routers}`；认证 API；RBAC 中间件；审计/Outbox/幂等/编号；最小前端页面；P0 验收报告 |
| B3 | `wbs`/`tasks` 最小迁移与 API；纵向切片测试；P1 启动评审记录 |

---

## 6. 验收标准（可执行）

### B1

- [ ] `alembic upgrade head` 在空 PostgreSQL 16 成功。
- [ ] `alembic downgrade base` 成功。
- [ ] `\dt` 显示核心 9 表；`pg_policies` 显示四命令策略。
- [ ] 无上下文 SELECT 返回 0 行；写入被拒。
- [ ] `SET app.tenant_id` 伪造无效。
- [ ] 错误引导密钥调用 `fn_context_open` 被拒。
- [ ] 跨租户/跨项目插入被复合 FK 拒绝。
- [ ] 至少 30 条真实 PG 用例通过，日志留档。

### B2

- [ ] 15 项 P0 退出条件逐项有真实测试证据。
- [ ] 12 类角色越权矩阵全部通过。
- [ ] 审计日志不可 UPDATE/DELETE。
- [ ] Outbox 事件与业务同事务；重复消费不产生重复副作用。
- [ ] 前端登录/项目切换可用。
- [ ] 远程 CI 全绿（不再是 UNKNOWN）。

### B3

- [ ] WBS/任务在真实 PG 建表并通过项目隔离。
- [ ] 新增模块不破坏 P0 权限/审计/事件。
- [ ] P1 启动评审通过。

---

## 7. 暂时禁止开展的工作

1. **禁止继续增加纯设计轮次**（除非是为解决 B1 实施中发现的阻塞缺陷）。
2. **禁止直接开发 P1-P4 业务功能**（WBS、CPM、成本、采购、库存、后勤）。
3. **禁止在 P0-01~P0-05 关闭前编写业务 ORM/迁移。**
4. **禁止用 Mock 替代真实 PostgreSQL 验证 RLS/复合 FK/成本/库存。**
5. **禁止绕过 RLS 或使用 `BYPASSRLS` 应用账号。**
6. **禁止把未推送的本地提交当作“已进入远程基线”。**
7. **禁止生产部署**；staging 也需在 B2 验收后另立授权。
8. **禁止在没有决策记录的情况下自行关闭 PD/OI。**

---

## 8. 进入下一阶段（B1）的条件

必须同时满足：

1. 负责人书面 Design Gate 结论（`PASS` 或 `HOLD`）；当前为 `PENDING_OWNER_REVIEW`。
2. R16 修订在远程 main（已满足）。
3. **B1 实施授权记录**：明确允许目录、ORM/迁移、数据库角色、业务表、测试环境、验收标准、禁止范围。
4. B-02~B-08 前置确认（`pgcrypto`、引导密钥、secret manager、TLS、SQL 参数日志、连接池、数据库角色）；B-01 PG16 部分满足。
5. 本项目允许新增 ORM/迁移/数据库角色，但仅限授权记录列出的 9 张表。
6. **PD-15 不是 B1 条件**；但在任何库存表、库存调拨或不变量函数实施前必须完成 PD-15 决策。

任一不满足，P0-B 实施标记 `BLOCKED`；**HOLD 不等于“有条件通过”，也不得“先实施后补验证”**。

---

## 9. 如果由我担任技术负责人：未来三个阶段安排

### 第一阶段：把设计变成可执行地基（B1）

- 只做 3 件事：Design Gate、真实 PG 安全基线、核心 9 表 + RLS + 30 条测试。
- 不做任何业务页面，不做任何 P1 表。
- 成功标志：空库一键迁移 + 越权测试真实通过。

### 第二阶段：P0 核心闭环（B2）

- 认证、RBAC、项目/成员、审计、Outbox、导入骨架、附件元数据、最小前端。
- 成功标志：公司-项目-成员-角色链路可演示，越权被拒，远程 CI 全绿。

### 第三阶段：P1 纵向切片而非全量（B3 → P1）

- 先用 WBS/任务两张表证明地基可承载进度域。
- 再按 P1 Backlog 逐项开发 CPM、基线、周计划、PPC。
- 每完成一个模块，必须同时交付：迁移、API、真实 PG 测试、审计/事件验证、文档更新。

**原则：** 每个阶段都以“可执行证据”而不是“文档页数”验收；每个新模块都必须复用 P0 的权限、隔离、审计、事件机制，不允许另起一套。

---

## 10. 建议的决策清单（提交负责人）

> 下表是**建议**，不构成授权，也不代表负责人已决定。

| 决策 | 选项 | 建议 |
|---|---|---|
| 是否批准 R16 Design Gate | 批准 / 打回 | 先审查，重点看上下文前置是否可满足 |
| 是否推送 R16 | 是 / 否 | 是（否则远程无法审查） |
| PD-15 库存表 RLS | 启用 / 不启用 | 启用，并把不变量函数改为受控 DEFINER |
| P0-B 实施范围 | 仅地基 / 地基+业务 | 仅地基（B1/B2） |
| 测试真实库 | 本地 Docker PG / 独立测试库 | 独立测试库，避免污染开发数据 |
| 是否允许新增迁移/ORM | 是 / 否 | 是（B1 起） |

---

## 11. 结论

**当前尚未获得任何实施授权。B1 数据库安全基础设施及第一批 9 张表均处于 `NOT AUTHORIZED` 状态。只有在负责人完成 Design Gate 书面审议、明确批准范围、签发独立 B1 实施授权，并确认全部规定前置条件后，才允许开始 B1。当前只允许审计、复核和文档修正。**

以下为未来计划，不构成当前授权：

- B1 的进入条件：负责人书面 Gate 结论 + 独立 B1 实施授权 + B-02~B-08 前置确认；PD-15 不作为 B1 条件，仅在任何库存相关工作前决策。
- B1 计划交付：核心 9 表迁移、RLS、上下文函数、30 条真实 PG 测试。
- B2/B3 必须分别等待 B1/B2 验收通过并另行签发授权；P1-P4 在此之前一律不启动。
- Design Gate 仍为 `PENDING_OWNER_REVIEW`；`HOLD` 不是“有条件通过”；`PASS` 不自动授权 B2/B3。
