# Construction Design Gate HOLD 定向修正报告

**任务编号：** CONSTRUCTION-DG-HOLD-REMEDIATION-001
**审议基线 SHA：** `2d4d3f29a6cb8f944c491efa6973cb06215079fc`
**父提交：** `15296e36b9ac55a53a09501a34d47a2974cc193e`
**日期：** 2026-12-07
**审议结论：** **DESIGN GATE HOLD**
**性质：** 定向设计修正与技术复核；**不是实施授权，不宣布 Gate PASS**

---

## 1. 任务与基线

| 项目 | 值 |
|---|---|
| 任务编号 | CONSTRUCTION-DG-HOLD-REMEDIATION-001 |
| 审议基线 | `2d4d3f29a6cb8f944c491efa6973cb06215079fc` |
| 父提交 | `15296e36b9ac55a53a09501a34d47a2974cc193e` |
| 基线提交数 / 受控文件 | 40 / 136 |
| 基线 Markdown / Python / TS+TSX | 51 / 31 / 15 |
| 远程 GitHub Actions | `[]`，0 次运行 → `UNVERIFIED / NOT RUN` |
| 当前测试执行 | 0（新增/修订测试全部 `NOT TESTED`） |

---

## 2. 缺陷一：R16-I01 TTL 语义

### 2.1 原文证据

- `04_DATABASE_DESIGN.md` §5.3.1 `security.fn_current_context()`：`AND c.expires_at > now();`
- §5.2.3 失败关闭矩阵：`registry expires_at <= now()`。
- `P0_B_DESIGN_REVIEW_REVISION_REPORT.md` R16-1.2 对象表：`expires_at>now()`。

**问题：** PostgreSQL `now()` 是事务开始时间。事务 A 内 token 到期后，只要事务不结束，`now()` 不推进，过期 token 仍会被判定有效。T-410 的“同一事务内等待后查询”因此无法成立。

### 2.2 三种时间函数比较

| 函数 | 语义 | 同一语句内 | 同一事务内新语句 | Volatility | 适用性 |
|---|---|---|---|---|---|
| `now()` / `transaction_timestamp()` | 事务开始时刻 | 固定 | **固定（缺陷根源）** | STABLE | 仅列默认值/事务时点 |
| `statement_timestamp()` | 当前语句开始时刻 | 固定 | **推进** | STABLE | **TTL 判定采用** |
| `clock_timestamp()` | 实际墙上时钟 | **实时变化** | 推进 | VOLATILE | 需要语句内即时失效时；须改 VOLATILE |

### 2.3 修复前后对照

| 位置 | 修复前 | 修复后 |
|---|---|---|
| `security.fn_current_context()` | `c.expires_at > now()` | `c.expires_at > statement_timestamp()` |
| §5.2.3 失败关闭矩阵 | `expires_at <= now()` | `expires_at <= statement_timestamp()` |
| R16 报告对象表 | `expires_at>now()` | `expires_at>statement_timestamp()` |
| §5.3.2 生命周期 | 未说明时钟语义 | 新增 TTL 时钟说明与 STABLE 兼容性 |

### 2.4 不变约束

- `backend_pid + xact_id + session_user` 三重绑定不变。
- 提交/回滚后 token 失效规则不变。
- 一事务一 token 不变。
- `fn_current_context()` 保持 `STABLE`；`statement_timestamp()` 为 STABLE，相容。
- TTL 以语句为边界：语句开始时仍有效的 token 可在该语句内完成；若需语句执行中即时失效，必须改用 `clock_timestamp()` 并把函数改 `VOLATILE`，另行评审。

### 2.5 测试

- **T-410 重写**：事务 A 内 TTL=1s → 等待 >1s → 不结束事务 A → 执行下一条独立 SQL → `fn_current_context()` 空、RLS fail-closed。
- **T-449**：同一事务内 `now()` 不推进 vs `statement_timestamp()` 推进。
- **T-450**：`clock_timestamp()` 的 VOLATILE 对照，说明为何不选。
- 全部 `NOT TESTED`；无真实 PostgreSQL 执行证据。

---

## 3. 缺陷二：cp_audit_ro 权限边界

### 3.1 原文矛盾

| 文档/位置 | 表述 |
|---|---|
| 04 §5.1 角色表 | `cp_audit_ro` RLS 绕过“允许但只读” |
| 04 §5.2.3 | “只读账号、可绕过但仅 SELECT” |
| 04 §5.2.4 | “BYPASSRLS 允许但只读” |
| 04 §5.3.2 | “仍受 RLS 策略约束，不因 BYPASSRLS 跳过审计范围” |
| 04 §5.3.3 | “行可见性由既有 BYPASSRLS 决定” |
| 06 §6 | 只写应用层权限，未定义数据库行可见性 |
| R16 报告 R16-1.5 | 只写“仅 SELECT”，未定义 BYPASSRLS |

**结论：** “有 BYPASSRLS”与“仍受 RLS 行过滤”不能同时成立；必须二选一。

### 3.2 方案 A / 方案 B

| 维度 | 方案 A（推荐） | 方案 B |
|---|---|---|
| BYPASSRLS | 无 | 有 |
| 行可见性 | RLS 限 tenant/project | 绕过 RLS，按导出授权集合 |
| 凭据/部署 | 普通审计只读凭据 | 独立凭据、独立部署、Secret Manager |
| token 作用 | 身份/操作关联 + 参与 RLS | 仅身份/操作关联，不承担行过滤 |
| 风险 | 泄露影响限于当前租户/项目 | 可能跨租户泄露 |
| 最小权限 | 符合 | 需强理由与补偿控制 |

### 3.3 本轮处理

- 新增 `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`，完整记录证据、A/B 差异、可见范围、凭据边界、威胁模型、测试影响、推荐方案与待批事项。
- 04/06/修订报告/一致性矩阵统一记录：**AUDIT-D1 APPROVED（方案 A）**；`cp_audit_ro` 无 BYPASSRLS、仅 SELECT、RLS 限 tenant/project；方案 B NOT APPROVED / DEFERRED；实施仍 **BLOCKED**（AUDIT-D4）。
- 负责人已正式批准 **方案 A**（AUDIT-D1）；未修改最终权威角色权限矩阵的实质授权值，仅同步为方案 A 的边界。
- 方案 B **NOT APPROVED / DEFERRED**；如未来需要，必须书面理由、独立凭据/部署、导出授权、使用记录、异常告警与风险接受。

### 3.4 测试

- **T-451**：方案 A 下跨租户/跨项目 SELECT 0 行；写操作 42501；仅 SELECT。后续校正已扩充为 A~E 五子场景（跨租户、同租户跨项目、无上下文、写权限、合法读取）。
- **T-272（后续校正）**：旧“BYPASSRLS 可读全部行”预期已随 AUDIT-D1 方案 A 失效；现为同租户跨项目/跨租户 0 行、合法项目内可读、写 42501。
- **T-452**：方案 B 条件测试；仅授权集合可读、无写权限、独立凭据、使用记录/告警。
- 全部 `NOT TESTED`；方案 B 未批准前不得实施。

---

## 4. 修改文件清单

| 文件 | 修改 |
|---|---|
| `docs/engineering/04_DATABASE_DESIGN.md` | TTL 改 `statement_timestamp()`；失败关闭矩阵同步；§5.3.2 增加时钟说明；cp_audit_ro 同步方案 A（无 BYPASSRLS） |
| `docs/engineering/06_RBAC_PERMISSION_MATRIX.md` | §6 增加 HOLD-001 AUDIT-01 OPEN/BLOCKED 说明；应用层权限点不变 |
| `docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md` | R16-1.2/1.3/1.4 同步 TTL；新增 R16-9 HOLD-001 修正章节 |
| `docs/engineering/P0_B_DESIGN_CONSISTENCY_MATRIX.md` | 新增 HOLD-001 TTL/AUDIT 行；Round 16 结论补充 |
| `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | T-410 重写；新增 T-449~T-452 |
| `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` | 新增审计角色决策文档 |
| 本报告 | 新增 |

**未修改：** `apps/`、ORM、Alembic、API、前端、Docker/生产配置、数据库设计原文中的其他业务规则。

---

## 5. 跨文档一致性核验

| 检查项 | 结果 |
|---|---|
| TTL 是否统一为 `statement_timestamp()` | 04 §5.3.1/§5.2.3、R16 对象表已统一 |
| 三重绑定/事务失效/一事务一 token | 未改变 |
| RLS 是否统一引用 `fn_current_*` | 未改变；仍为唯一入口 |
| cp_audit_ro 是否仍有 RLS/BYPASSRLS 冲突 | 04/06/R16/矩阵已统一为方案 A（无 BYPASSRLS、RLS 限 tenant/project）；历史矛盾仅保留为证据 |
| 方案 A/B 是否跨文档一致 | 决策文档、04、06、R16、矩阵、测试计划一致 |
| 未决事项是否仍 OPEN | SCOPE-OPEN-01~05、PD-06/11/12/13/14/15/16/17/18/19 全部 OPEN |
| 测试是否被标记 PASS | 否；T-410/T-449~T-452 全部 `NOT TESTED` |
| 设计原文是否被越权改写 | 否；仅修正 TTL 与统一 OPEN 标记，未替负责人选 A/B |

---

## 6. 未解决事项

| 编号 | 状态 | 说明 |
|---|---|---|
| AUDIT-D1 | **APPROVED：方案 A** | cp_audit_ro 无 BYPASSRLS、仅 SELECT、RLS 限 tenant/project |
| AUDIT-D2 | **NOT ACCEPTED** | 不接受普通审计账号承担跨租户泄露风险 |
| AUDIT-D3 | **DEFERRED** | 当前不实施特权导出账号 |
| AUDIT-D4 | **设计批准；实施 BLOCKED** | 不创建角色/表，不执行 DDL/DML |
| SCOPE-OPEN-01 | OPEN | `user_roles.supplier_id` |
| SCOPE-OPEN-02 | OPEN | `companies` RLS |
| SCOPE-OPEN-03 | OPEN | `audit_logs.actor_id` 复合外键 |
| SCOPE-OPEN-04 | OPEN | `idempotency_records` TTL |
| SCOPE-OPEN-05 | OPEN | 第一批 9 张表是否冻结 |
| PD-06/11/12/13/14/15/16/17/18/19 | 全部 OPEN | 本轮未替负责人决策 |
| P0-01 | OPEN / HOLD | Design Gate HOLD，未 PASS |
| P0-04 | OPEN / BLOCKED | 安全前置未落地 |
| P1-09 | OPEN / NOT RUN | 远程 CI 0 次运行 |
| P1-12 | OPEN | 452 条测试未执行 |
| T-410/T-449/T-450/T-451/T-452 | 全部 NOT TESTED | T-451 为方案 A 必测；T-452 为方案 B 未来条件测试 |
| 测试总量（T-001~T-452） | 452 | 已执行 0；通过 0；NOT TESTED 452 |
| GitHub Actions | 0 次运行 | `UNVERIFIED / NOT RUN` |

**PD-15：** 不阻塞 B1 第一批 9 表；库存/调拨/不变量函数实施前必须决策。

---

## 7. Design Gate 与授权状态

| 项目 | 状态 |
|---|---|
| Design Gate | **HOLD**（负责人已作出） |
| B1 | `NOT AUTHORIZED` |
| B2 | `NOT AUTHORIZED` |
| B3 | `NOT AUTHORIZED` |
| 数据库 DDL/DML | `NOT AUTHORIZED` |
| ORM | `NOT AUTHORIZED` |
| Alembic 业务迁移 | `NOT AUTHORIZED` |
| 业务 API | `NOT AUTHORIZED` |
| 审计文档修正 | `ALLOWED` |
| 远程代码审查 | `ALLOWED` |

**HOLD 含义：** 不批准数据库实施、ORM、Alembic 业务迁移、业务 DDL/DML、B2/B3；必须先关闭明确列出的阻断项。**HOLD 不是“有条件通过”。**

---

## 8. 结论

- TTL 缺陷已按 `statement_timestamp()` 修复（设计层），测试 T-410/T-449/T-450 仍 `NOT TESTED`。
- `cp_audit_ro` 矛盾已统一：负责人批准 **方案 A**（无 BYPASSRLS、仅 SELECT、RLS 限 tenant/project）；方案 B NOT APPROVED / DEFERRED；实施仍 BLOCKED（AUDIT-D4）。
- 未修改任何程序代码、ORM、迁移、API、前端或生产配置；未执行 DDL/DML。
- Design Gate 状态为 **HOLD**；B1/B2/B3 均未授权。
- 本轮提交推送后立即停止，等待负责人再次独立审查。
