# Construction P0-B Design Gate 阻断条件与 B1 实施前置依赖专项审计

**任务编号：** CONSTRUCTION-P0B-GATE-READINESS-DEPENDENCY-AUDIT-001
**审计基线：** `40cc4091d98483988cc7def3f89b65c471ce74c4`
**父提交：** `e7ab669deada575bdfd898ca02e7a31eb1a7d340`
**日期：** 2026-12-07
**性质：** 只读独立审计；**不是 Design Gate PASS，不是 B1 实施授权**

---

## 1. 实际仓库基线

| 项目 | 实际结果 |
|---|---|
| 远程 main HEAD | `40cc4091d98483988cc7def3f89b65c471ce74c4` |
| 父提交 | `e7ab669deada575bdfd898ca02e7a31eb1a7d340` |
| 提交数 | 44 |
| 受控文件 | 139 |
| Markdown / Python / TS+TSX | 54 / 31 / 15 |
| 工作区 | clean |
| GitHub Actions | `[]`，0 次运行 → `UNVERIFIED / NOT RUN` |
| Design Gate | `HOLD`（负责人已作出） |
| AUDIT-D1 | `APPROVED（方案 A）` |
| AUDIT-D4 | `IMPLEMENTATION BLOCKED` |
| B1/B2/B3 | `NOT AUTHORIZED` |
| 真实 PostgreSQL 业务表 | 0 |
| 测试计划 / 已执行 / NOT TESTED | 452 / 0 / 452 |

**与任务书基线对比：** HEAD、父提交、提交数、文件数均一致；远程无新增提交。

---

## 2. 当前状态摘要

- P0-A 工程骨架存在且本地测试可运行；P0-B 业务表、ORM、Alembic 业务迁移均为 0。
- 设计文档已完成 R16 + HOLD-001 修订；TTL-01 静态审查通过；AUDIT-D1 方案 A 已批准。
- 452 条测试全部是设计层测试计划，0 执行；真实 PostgreSQL 16 测试为 0。
- 当前 `HOLD` 是负责人决定，不是“有条件通过”；B1 实施未获授权。
- 现有文档存在“Gate 决策被放进 B1 任务、B1 退出又要求 Gate PASS”的排序问题，以及部分 B 类前置被写成 B1 启动条件。

---

## 3. B-01～B-11 逐项审查

**证据来源：** `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md:144-156`。

分类定义：**A=Gate PASS 前**；**B=B1 授权前**；**C=B1 实施/验收中**；**D=后续阶段**。

| 编号 | 设计是否明确 | 仓库实施证据 | 必须真实 PG | 必须 DDL/对象 | 可在授权前完成 | 只能 B1 中完成 | 分类 | 不满足阻断阶段 | 审计判断 |
|---|---|---|---|---|---|---|---|---|---|
| B-01 PostgreSQL 版本 | 部分：设计依赖 PG16 | 本地容器 16.15，无生产/测试库证据 | 是（验收） | 否 | 确认测试库版本与扩展可用性 | 实际建库 | **B**（确认）/ C（验收） | B1 授权 | 不能把本地容器当作测试环境已满足 |
| B-02 `pgcrypto` | 是：要求安装到 `security` | 无创建记录 | 是 | 是（`CREATE EXTENSION`） | 确认允许安装、版本、schema | 安装扩展 | **B**（许可/方案）/ C（安装） | B1 授权 / B1-02 | “设计已写明”不等于已安装 |
| B-03 引导密钥来源 | 部分：仅要求服务端持有 | 无生成/长度/注入/轮换证据 | 否 | 否 | 确定生成方式、长度、注入路径、轮换周期 | 实际注入与轮换演练 | **B** | B1 授权 | 这是方案确认，不是 DDL |
| B-04 Secret Manager | 是：要求 secret manager | 无选型/配置证据 | 否 | 否 | 选定服务、路径、权限、开发隔离 | 部署配置与演练 | **B** / C（部署） | B1 授权 | 不得以 `.env` 或镜像代替 |
| B-05 TLS | 部分：要求 TLS | 无强制 TLS 证据 | 是（连接验收） | 否 | 确定应用→PG、客户端→API 强制策略 | 配置并验证 | **B** / C（验收） | B1 授权 | 设计提及不等于已强制 |
| B-06 SQL 参数日志 | 部分：要求关闭参数日志 | 无 `log_statement`/`log_min_duration` 证据 | 是（配置核验） | 否 | 确定关闭策略与审计脱敏 | 实际配置核验 | **B** / C（核验） | B1 授权 | 需区分数据库日志与应用审计日志 |
| B-07 连接池模式 | 部分：要求 session/transaction | 无池配置证据 | 是（行为验收） | 否 | 确定 session/transaction 模式与 `RESET ALL` | 配置并验证 token 不串用 | **B** / C（验收） | B1 授权 | statement 模式会破坏 backend 绑定 |
| B-08 数据库角色 | 是：5 个角色及边界 | 设计有，角色未创建 | 是 | **是（CREATE ROLE/GRANT）** | 确认角色清单、成员、NOBYPASSRLS 方案 | **创建角色与授权** | **B**（设计/授权）/ **C**（创建） | B1 授权 / B1-02 | 角色创建属于 B1 实施，不应要求授权前完成 |
| B-09 DEFINER 固定 search_path | 是：要求 `SET search_path` | 无 `proconfig` 证据 | 是 | 是（函数创建后检查） | 静态审查 DDL 模板 | 查 `pg_proc.proconfig` | **A**（静态）/ **C**（验收） | Gate / B1 验收 | 静态可审 SQL；`proconfig` 必须真实库 |
| B-10 REVOKE PUBLIC | 是：要求 REVOKE | 无实际授权矩阵 | 是 | 是（GRANT/REVOKE） | 静态审查迁移模板 | 查询 `information_schema`/`pg_class` 验证 | **A**（静态）/ **C**（验收） | Gate / B1 验收 | 设计规定不等于已执行 |
| B-11 失败关闭 | 是：有失败关闭矩阵 | 无运行证据 | 是 | 是（RLS/函数已建） | 静态审查矩阵完整性 | 无上下文/空 scope/越权测试 | **A**（静态）/ **C**（验收） | Gate / B1 验收 | 不能仅凭文档证明运行时 fail-closed |

**结论：**

- B-01~B-08 主要是 **B 类授权前确认**，其中 B-02/B-08 的实际安装/创建属于 **C 类**。
- B-09~B-11 的静态设计可在 Gate 审查，真实属性/权限/行为属于 **C 类 B1 验收**。
- 当前决策包把 B-02~B-08 统一写成“实施前置”，但其中包含只能实施后验证的内容，这是循环依赖的根源之一。

---

## 4. Gate 循环依赖分析

### 4.1 问题 A：B-08 数据库角色

**证据：**

- `CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md:151`：B-08 状态“未落地”，要求“角色创建、成员继承、BYPASSRLS 禁止”。
- `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:101-107`：B1-02 的任务就是“创建数据库角色、安装 pgcrypto、创建上下文表/函数”。
- `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:57`：要求“B-02~B-08 前置确认后”才允许开始 B1。

**矛盾：** B-08 的实际“创建角色”只能在 B1 内完成，却被写成 B1 启动前置；若严格执行，B1 永远无法启动。

**最小修复建议：**

- 将 B-08 拆为：
  - B-08a 角色设计/清单/NOBYPASSRLS 方案（B 类，授权前确认）；
  - B-08b 角色创建与 GRANT（C 类，B1-02 执行）。
- Gate PASS 只审 B-08a，不要求角色已存在；B1 授权明确允许创建 5 个角色；B1 验收检查角色属性。

### 4.2 问题 B：B-09 固定 search_path

**证据：** 决策包 `:152` 标注“需实施验证”，设计要求已写明；`04_DATABASE_DESIGN.md` 的函数定义包含 `SET search_path = public`。

**判断：**

- 设计层：Gate 可审查 DDL 是否包含 `SET search_path`、是否全限定 `security.digest`。
- 运行层：`pg_proc.proconfig` 只能在实际创建函数后查询，属于 B1-02 验收。
- **不应要求 Gate PASS 前存在 `proconfig` 证据。**

### 4.3 问题 C：B-10 REVOKE PUBLIC

**证据：** 决策包 `:153`“需实施验证”；设计要求已写明 REVOKE，但无授权矩阵查询结果。

**判断：**

- Gate：静态审查迁移脚本是否包含 REVOKE、默认权限策略是否明确。
- B1：实际执行 REVOKE，并查询 `information_schema.routine_privileges` / `pg_class.relacl` 验证。
- **不能把“设计有 REVOKE”写成“已经 REVOKE”。**

### 4.4 问题 D：B-11 失败关闭

**证据：** 决策包 `:154`“未确认”；`04_DATABASE_DESIGN.md` 有失败关闭矩阵，但 0 真实 PG 执行。

**判断：**

- 静态：可审查矩阵是否覆盖无上下文、空 scope、跨租户、跨项目、过期 token、伪造 GUC。
- 运行：必须创建角色/函数/RLS 后执行 T-410/T-451 等，属于 B1-04/B1-05 验收。
- **不能仅凭文档宣布 fail-closed 已成立。**

### 4.5 问题 E：452 条测试与 B1 的顺序

**证据：** `P0_B_DESIGN_REVIEW_TEST_PLAN.md:756`：452 条、0 执行、NOT TESTED 452；`CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:132` 仍写“448 条全做完”。

**矛盾：**

- 452 条中包含必须在 B2/B3 甚至 P3 才能执行的用例；要求 B1 前全部执行不可能。
- B1 退出条件写“至少 30 条真实 PG 用例通过（不是 448 条全做完）”，但数字仍是旧的 448，且未定义 30 条属于哪些编号。

**最小修复建议：**

- 明确 B1 只执行与“安全基础设施 + 第一批 9 表 + RLS + 上下文”相关的子集。
- 建议最低集合：T-01~T-15 中与身份/RLS 相关项、T-404~T-413、T-449~T-451，以及第一批表约束用例；具体编号由 B1 授权记录冻结。
- 其余测试按 B2/B3/P3 分批，不要求在 B1 前执行。
- 将 `:132` 的 448 更新为 452，并注明“不是全部执行”。

### 4.6 问题 F：B1 退出条件与 B1-01 的循环

**证据：**

- `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:92`：B1-01 是“负责人审查 R16 并作出 Design Gate 决定”。
- `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:128-130`：B1 退出条件第一项是“Design Gate PASS 且远程可审查”。

**矛盾：** Gate 决策被放在 B1 内部（B1-01），B1 退出又要求 Gate PASS；如果 Gate HOLD，B1 不能开始，也就无法执行 B1-01 的 Gate 决策。

**最小修复建议：**

- 将“Design Gate 决策”移出 B1 任务序列，命名为 **G0 Gate Review**（B1 授权之前）。
- B1-01 改为“B1 实施授权确认与环境准备”，不再承担 Gate 决策。
- B1 退出条件改为“B1 实施授权记录存在 + 验收通过”，不再重复要求 Gate PASS。
- 该修改只涉及流程定义，不改变 HOLD 结论。

---

## 5. 452 条测试分阶段执行建议

> 不伪造每类精确条数；按测试计划字段“需要真实 PG”和编号区间归类。当前总数为 452，已执行 0。

| 类别 | 内容 | 最早可执行时间 | 必要环境 | 当前状态 |
|---|---|---|---|---|
| 1. 静态设计审查 | 设计一致性、SQL 模板、权限矩阵文本、失败关闭矩阵 | 现在 | 文档 | 部分已做；不计为真实测试 |
| 2. B1 安全基础设施测试 | 角色属性、pgcrypto、上下文表/函数、token TTL、REVOKE、proconfig | B1-02 完成后 | 真实 PG16 + 5 角色 + 扩展 | 0 执行 |
| 3. B1 第一批 9 表及 RLS | 复合 FK、唯一键、有效任职触发器、租户/项目 RLS、T-451 | B1-03/B1-04 完成后 | 真实 PG16 + 9 表 + RLS | 0 执行 |
| 4. B2 核心功能测试 | 审计/Outbox/幂等/编号、认证/RBAC API | B2 实施后 | 完整后端 + PG | 0 执行 |
| 5. 后续条件测试 | P2/P3 成本、库存、调拨、方案 B 导出 T-452 | P2/P3 或方案 B 批准后 | 对应模块 + PG | 0 执行 |

**建议 B1 最低测试集：**

- 上下文：T-410、T-449、T-450；
- 审计只读：T-451（A~E）、T-272；
- 第一批表：T-01~T-15 中与 9 表相关项、T-404~T-413；
- 权限：T-238、T-303、T-353、T-414 的只读/EXECUTE 拒绝；
- 具体清单由 B1 授权记录冻结，B1 验收只对这些编号负责。

**不得**要求 B1 前执行 452 条；**不得**把静态审查算作真实测试；**不得**把 0 执行写成通过。

---

## 6. 第一批 9 张表冻结条件审查

**证据：** `P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md:30-41`（9 张表来源）、`:47-85`（逐表）、`:93-94`（user_roles/companies）、`:179-183`（SCOPE-OPEN）。

### 6.1 范围一致性

| 检查项 | 结果 |
|---|---|
| 第一批 9 张表 | `companies`、`users`、`roles`、`permissions`、`role_permissions`、`project_groups`、`projects`、`project_teams`、`user_roles` |
| 与 14 Backlog | 对齐 CORE-04（6 张）+ CORE-06（3 张） |
| `project_groups` | 已纳入；`projects.group_id` FK 依赖其 `(tenant_id, id)` 唯一键 |
| 7/8/9 数量不一致 | 旧报告已修正为 9；当前矩阵一致 |
| `user_roles.supplier_id` | P0 可空列、不建 FK；唯一键含该列（SCOPE-OPEN-01） |
| `companies` RLS | 自读策略；`cp_app` 无写权（SCOPE-OPEN-02） |

### 6.2 SCOPE-OPEN 阻断关系

| 编号 | 是否阻断第一批 9 表 | 最迟决策点 | 理由 |
|---|---|---|---|
| SCOPE-OPEN-01 `user_roles.supplier_id` | **是（结构）** | B1 授权前 | 决定是否建列及唯一键列数；影响 `user_roles` DDL |
| SCOPE-OPEN-02 `companies` RLS | **是（RLS）** | B1 授权前 | 9 表 RLS 的第一张表；自读策略需确认 |
| SCOPE-OPEN-03 `audit_logs.actor_id` FK | 否 | B2/第二批次 | `audit_logs` 不在第一批 9 表 |
| SCOPE-OPEN-04 `idempotency_records` TTL | 否 | B2/P1 | 该表不在第一批 |
| SCOPE-OPEN-05 第一批是否冻结 | **是（范围）** | B1 授权前 | 不冻结则无法确定迁移清单 |
| PD-15 库存 RLS | 否（第一批） | P3 库存实施前 | 不阻断 9 表；库存/调拨/不变量函数前必须决策 |

### 6.3 结构性判断

- 9 表范围本身没有发现必须新增/删除的表；`project_groups` 必须保留。
- SCOPE-OPEN-01/02/05 必须在 **B1 授权前**由负责人决定；其中 01/02 也影响设计完整性，建议在 Gate 阶段一并确认。
- SCOPE-OPEN-03/04 可延期，不阻断第一批。
- 未发现必须通过“临时约束 + 后续迁移”才能实施的不可逆结构问题；`supplier_id` 可空列方案可避免 P0 建 `suppliers`。

---

## 7. Design Gate / B1 授权 / B1 验收边界

| 概念 | 定义 | 当前证据 | 不应包含 |
|---|---|---|---|
| Design Gate | 设计是否完整、内部一致、可实施 | 决策包 `:25-36`、`:258-264` 已声明分离；当前 `HOLD` | 不要求角色/表/函数已创建；不以真实 PG 测试通过为 PASS 条件 |
| B1 实施授权 | 明确目录、对象、角色、迁移、测试环境、验收范围 | 当前无授权记录；`CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:72-78` 已声明 Gate PASS 不自动授权 | 不等于 Gate PASS；不等于 B2/B3 授权 |
| B1 验收 | 真实 PG 验证安全基础设施、9 表、RLS、上下文、测试子集 | 0 执行；`P0_B_DESIGN_REVIEW_TEST_PLAN.md:756` | 不等于 Gate PASS；不要求 452 条全部执行 |

**发现的混淆：**

1. `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md:57` 把 B-02~B-08 全部列为 B1 启动前置，其中 B-08 角色创建、B-02 扩展安装属于 B1 实施内容。
2. `:92` 把 Gate 决策放进 B1-01，`:130` 又把 Gate PASS 作为 B1 退出条件，形成循环。
3. `:132` 仍写 448 条，与当前 452 条不一致。
4. `README.md:179` 仍写“只有负责人完成 Design Gate 书面审议…才允许开始 B1”，但负责人已作出 HOLD；应改为“HOLD 解除/Gate PASS 后另行授权”，避免被读成尚未审议。

> 以上为审计发现，未修改原文；最小修复建议见第 4 节。

---

## 8. A/B/C/D 四类阻断项

### A 类：Design Gate PASS 前必须解决

| 编号 | 当前状态 | 证据 | 阻断对象 | 解决动作 | 验收证据 |
|---|---|---|---|---|---|
| A-01 | OPEN | SCOPE-OPEN-01（矩阵 `:179`） | 9 表 DDL 设计 | 决定 `supplier_id` 是否建列及唯一键列数 | 负责人书面决定 |
| A-02 | OPEN | SCOPE-OPEN-02（矩阵 `:180`） | `companies` RLS | 确认自读策略与写边界 | 设计确认 + Gate 记录 |
| A-03 | OPEN | 本报告 4.6 | Gate/B1 排序 | 将 Gate 决策移出 B1；修正退出条件 | 流程文档修订 |
| A-04 | OPEN | 本报告 4.5；next phase `:132` | 测试口径 | 448→452；定义 B1 子集 | 文档修订 + 授权记录 |

> 说明：A-03/A-04 是文档/流程一致性问题，不是数据库设计缺陷；但会直接造成 Gate 与 B1 循环，应在 Gate 前修正。

### B 类：B1 实施授权前必须确认

| 编号 | 当前状态 | 证据 | 阻断对象 | 解决动作 | 最迟阶段 |
|---|---|---|---|---|---|
| B-01 | 部分满足 | 决策包 `:144` | B1 环境 | 确认测试库 PG16 版本/扩展 | B1 授权 |
| B-02 | 未落地 | `:145` | 上下文 | 确认允许安装 pgcrypto、schema | B1 授权 |
| B-03 | 未确认 | `:146` | 密钥 | 生成/长度/注入/轮换方案 | B1 授权 |
| B-04 | 未落地 | `:147` | 密钥 | 选定 Secret Manager 与权限 | B1 授权 |
| B-05 | 未确认 | `:148` | 传输 | 强制 TLS 策略 | B1 授权 |
| B-06 | 未确认 | `:149` | 日志 | 关闭参数日志/脱敏 | B1 授权 |
| B-07 | 未确认 | `:150` | 连接 | session/transaction 模式 | B1 授权 |
| B-08a | 设计明确 | `:151` | 角色设计 | 确认 5 角色清单、NOBYPASSRLS | B1 授权 |
| B-09a | 设计明确 | `:152` | 函数模板 | 静态审查 search_path | B1 授权 |
| B-10a | 设计明确 | `:153` | 权限模板 | 静态审查 REVOKE | B1 授权 |
| B-11a | 设计明确 | `:154` | fail-closed 逻辑 | 静态审查矩阵 | B1 授权 |
| B-12 | OPEN | 矩阵 `:183` | 范围 | SCOPE-OPEN-05 冻结 9 表 | B1 授权 |

### C 类：B1 实施过程中完成并验证

| 编号 | 内容 | 对应 B1 任务 | 验收证据 |
|---|---|---|---|
| C-01 | 创建 5 个角色（NOBYPASSRLS） | B1-02 | `pg_roles` 查询 |
| C-02 | 安装 pgcrypto、创建 security schema/上下文表/函数 | B1-02 | `\dx`、`pg_proc` |
| C-03 | 创建第一批 9 表、FK、唯一键、触发器 | B1-03 | `\dt`、`pg_constraint` |
| C-04 | 启用 RLS/FORCE RLS、四命令策略 | B1-04 | `pg_policies`、跨租户 0 行 |
| C-05 | `proconfig` 固定 search_path、REVOKE PUBLIC | B1-02/B1-04 | `pg_proc.proconfig`、权限查询 |
| C-06 | fail-closed 与 T-451/T-410/T-449/T-450 | B1-05 | 测试报告（真实 PG） |
| C-07 | 第一批表约束与 RLS 子集测试 | B1-05 | 至少 30 条真实 PG 通过（具体清单由授权冻结） |

### D 类：后续阶段解决

| 编号 | 内容 | 最迟阶段 | 说明 |
|---|---|---|---|
| D-01 | SCOPE-OPEN-03 `audit_logs.actor_id` FK | B2/第二批次 | 不阻断第一批 9 表 |
| D-02 | SCOPE-OPEN-04 幂等 TTL | B2/P1 | 不阻断第一批 |
| D-03 | PD-15 库存 RLS | P3 库存实施前 | 不阻断 9 表 |
| D-04 | PD-06/11/12/13/14/16/17/18/19 | 对应阶段 | 本轮不关闭 |
| D-05 | T-452 方案 B 导出 | 方案 B 批准后 | 当前 NOT APPROVED / DEFERRED |

---

## 9. 推荐执行顺序

1. **G0 Gate 修正（文档层）**：修正 Gate/B1 循环、448→452、B-08 拆分；不涉及代码。
2. **A 类决策**：SCOPE-OPEN-01/02/05；负责人书面确认。
3. **Gate Review**：仅审设计完整性、A 类关闭、B-09a/B-10a/B-11a 静态证据；作出 PASS/HOLD。
4. **B1 实施授权**：明确目录、5 角色、pgcrypto、security schema、9 表、RLS、测试环境、B1 测试子集、禁止范围。
5. **B1-01 环境准备**：PG16、pgcrypto 许可、secret、TLS、日志、连接池（B 类确认项落地）。
6. **B1-02 安全基础设施**：创建角色/扩展/表/函数；验证 proconfig/REVOKE。
7. **B1-03 第一批 9 表**：按矩阵顺序迁移；验证 FK/唯一键/触发器。
8. **B1-04 RLS + 权限**：四命令策略、fail-closed、T-272/T-451。
9. **B1-05 测试子集**：真实 PG 执行；输出报告；B1 验收。
10. B1 验收通过后，另行审议 B2；B2 通过后 B3；P2/P3 按 D 类。

**关键：** Gate PASS 不得以“角色已创建/452 条测试已通过”为条件；B1 授权不得以“Gate PASS”自动推导；B1 验收不得要求 B2/B3 测试。

---

## 10. 负责人必须作出的决策

| 编号 | 决策 | 选项 | 建议 |
|---|---|---|---|
| GD-01 | 是否修正 Gate/B1 循环定义 | 修正 / 保持 | 修正（G0） |
| GD-02 | SCOPE-OPEN-01 `user_roles.supplier_id` | P0 建可空列 / 不建列 | P0 建空列，唯一键 5 列；P3 补 FK |
| GD-03 | SCOPE-OPEN-02 `companies` RLS | 自读 / 其他 | 自读；cp_app 无写 |
| GD-04 | SCOPE-OPEN-05 冻结 9 表 | 冻结 / 调整 | 冻结；变更走新决策 |
| GD-05 | B 类前置是否满足 | 确认 / 补方案 | 逐项书面确认 B-01~B-08a |
| GD-06 | B1 授权范围与测试子集 | 批准 / 打回 | 仅 9 表 + 安全基础设施；冻结最低测试集 |
| GD-07 | Design Gate 结论 | PASS / HOLD | 当前 HOLD；A 类关闭后再审 |
| GD-08 | PD-15 时点 | 现在 / P3 前 | P3 前，且库存/调拨前必须 |

---

## 11. 最终审计结论

1. **未发现新的数据库设计正确性缺陷**；HOLD-001 的 TTL 修复与 AUDIT-D1 方案 A 已在设计层闭合。
2. **主要问题是阶段排序与定义混淆**：B-08 角色创建、B-02 扩展安装被写成 Gate 前置；Gate 决策被放进 B1，B1 退出又要求 Gate PASS；448/452 口径不一致。这些会形成循环依赖或错误阻断。
3. **真正的 A 类 Gate 阻断**是 SCOPE-OPEN-01/02/05 的范围决策，以及 A-03/A-04 的流程/口径修正；不是“先建角色/先跑 452 条测试”。
4. **B1 启动条件**应是：Gate PASS（设计层）+ 独立 B1 授权 + B 类确认；**B1 验收条件**是 C 类真实 PG 结果，两者必须分开。
5. 当前 **Design Gate 仍为 HOLD**，B1/B2/B3 均 **NOT AUTHORIZED**；本轮未修改任何设计原文、源代码、ORM、迁移或数据库对象。

**建议：** 先做 G0 文档修正与 A 类决策，再进行 Gate Review；不要把 B1 实施内容倒置为 Gate 前置。完成上述后，B1 才具备可执行的启动条件。

---

## 12. 本轮边界声明

- 仅新增本审计报告；未修改 `04/05/06/08/14` 等权威设计原文，未修改源代码、ORM、Alembic、API、前端、Worker、Docker/生产配置。
- 未执行任何数据库连接、DDL/DML、角色创建或权限修改。
- 未关闭任何 SCOPE-OPEN/PD/OI。
- 未宣布 Design Gate PASS，未签发 B1/B2/B3 授权，未改变 452 条测试的 0 执行状态。
