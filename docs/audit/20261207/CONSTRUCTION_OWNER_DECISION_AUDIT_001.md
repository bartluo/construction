# Construction 负责人决策记录（AUDIT-001）

**任务编号：** CONSTRUCTION-DG-OWNER-DECISION-RECORD-001
**记录日期：** 2026-12-07
**审议基线 SHA：** `e0dba40d820beaf8621b8fbaff9472b50c56872d`
**决策记录首次引入提交 SHA：** `bc2cfa48996c0bb8c34afb2eb45e1d2269f4d12a`
**该提交 parent SHA：** `e0dba40d820beaf8621b8fbaff9472b50c56872d`
**本轮后续校正提交 SHA：** 由后续审计记录登记；本文件不写入尚未产生的 SHA，避免循环引用。
**性质：** 负责人决策落档；**不是实施授权，不是 Design Gate PASS**

---

## 1. 背景

项目负责人对 R16/HOLD-001 修订进行独立审议后作出 **DESIGN GATE HOLD**，并针对 `cp_audit_ro` 行可见性模型作出正式选择：**方案 A**。本轮将决定落档并同步设计文档，不进行任何数据库或程序实施。

---

## 2. TTL-01 修复审查结论

| 项目 | 结论 |
|---|---|
| 修复内容 | `security.fn_current_context()` 由 `expires_at > now()` 改为 `expires_at > statement_timestamp()` |
| 静态设计审查 | **通过**：`statement_timestamp()` 为 STABLE，与函数属性相容；每条新 SQL 语句开始时推进 |
| 事务开始时钟 | `now()` 固定于事务开始，长事务内不推进，是原缺陷根源 |
| 墙上时钟 | `clock_timestamp()` 为 VOLATILE；若采用须把函数改 VOLATILE，另行评审 |
| 三重绑定 | `backend_pid + xact_id + session_user` 不变 |
| 事务边界 | 提交/回滚后失效、一事务一 token 不变 |
| 真实 PostgreSQL 测试 | **NOT TESTED**（0 条执行） |

**结论：** 设计层修复完成；不得写成测试通过。

---

## 3. AUDIT-D1～D4 正式决定

| 编号 | 决定 | 状态 |
|---|---|---|
| AUDIT-D1 | `cp_audit_ro` 采用租户/项目范围内审计只读模型（方案 A） | **APPROVED** |
| AUDIT-D2 | 不接受普通审计账号承担跨租户泄露风险；不批准将 BYPASSRLS 赋予 `cp_audit_ro` | **NOT ACCEPTED** |
| AUDIT-D3 | 当前不批准特权导出账号实施；不创建相关角色/凭据/配置 | **DEFERRED** |
| AUDIT-D4 | 记录方案 A ≠ 批准数据库实施；不创建角色/表、不建 ORM/迁移、不执行 DDL/DML | **设计批准；实施 BLOCKED** |

---

## 4. 方案 A 权限边界

1. `cp_audit_ro` **不具有 BYPASSRLS**。
2. 仅具有 **SELECT** 权限。
3. 数据可见性受 **PostgreSQL RLS** 约束。
4. 必须使用经过验证的上下文 token。
5. 租户与项目范围由 RLS 策略约束（tenant/project）。
6. 无有效上下文时 **fail-closed**。
7. 不得用作跨租户导出账号。
8. 不得作为 API 或 Worker 的共享数据库账号。
9. 未来如需跨租户审计导出，必须另建独立特权角色、独立凭据、独立部署、导出授权、使用日志和异常告警，不能扩大普通审计账号权限。

**方案 A 是当前权威设计。** 历史文档中“允许 BYPASSRLS / 仍受 RLS”的矛盾仅作为历史证据保留。

---

## 5. 方案 B 未批准原因

- 违反最小权限原则，扩大凭据泄露的爆炸半径。
- BYPASSRLS 可使普通审计账号跨租户读取，风险不可接受。
- 当前无独立部署/独立凭据/导出授权/异常告警的实施方案。
- 因此 **NOT APPROVED / DEFERRED**；不创建相关角色、凭据或配置。

---

## 6. 测试数量与执行状态

| 项目 | 数值 |
|---|---:|
| 测试计划总数（T-001~T-452） | **452** |
| 已执行 | **0** |
| 通过 | **0** |
| 失败 | **0** |
| 跳过 | **0** |
| NOT TESTED | **452** |
| 真实 PostgreSQL 16 测试 | **0** |
| GitHub Actions | **0 次运行，UNVERIFIED / NOT RUN** |

- T-410、T-449、T-450、T-451 全部 **NOT TESTED**；不得标记 PASS。
- T-451 为方案 A 必测用例；T-452 为方案 B 未来条件测试，不是当前实施要求。
- 历史审计报告中“448 条”是 HOLD-001 之前的时点记录；当前统一为 **452 条**，不得再把 448 当作当前统计。

---

## 7. 未决范围事项

### SCOPE-OPEN

| 编号 | 状态 |
|---|---|
| SCOPE-OPEN-01 `user_roles.supplier_id` | **OPEN** |
| SCOPE-OPEN-02 `companies` RLS | **OPEN** |
| SCOPE-OPEN-03 `audit_logs.actor_id` 复合外键 | **OPEN** |
| SCOPE-OPEN-04 `idempotency_records` TTL | **OPEN** |
| SCOPE-OPEN-05 第一批 9 张表是否正式冻结 | **OPEN** |

### PD 未决项

PD-06、PD-11、PD-12、PD-13、PD-14、PD-15、PD-16、PD-17、PD-18、PD-19：**全部保持 OPEN**。

**PD-15：** 不阻塞 B1 第一批 9 张核心表；库存、调拨及库存不变量函数实施前必须作出正式决定。

---

## 8. Design Gate 与授权状态

| 项目 | 状态 |
|---|---|
| Design Gate | **HOLD** |
| B1 | `NOT AUTHORIZED` |
| B2 | `NOT AUTHORIZED` |
| B3 | `NOT AUTHORIZED` |
| 数据库 DDL/DML | `NOT AUTHORIZED` |
| ORM | `NOT AUTHORIZED` |
| Alembic 业务迁移 | `NOT AUTHORIZED` |
| 业务 API | `NOT AUTHORIZED` |
| 审计文档修正 | `ALLOWED` |
| 远程代码审查 | `ALLOWED` |

**HOLD 原因：** TTL 修复仅静态通过、真实 PG 未验证；AUDIT-D4 未授权实施；B-02~B-08 安全前置未落地；452 条测试 0 执行；Design Gate 未 PASS。**HOLD 不是有条件通过。**

---

## 9. 本轮修改文件清单

1. `README.md`
2. `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`
3. `docs/engineering/04_DATABASE_DESIGN.md`
4. `docs/engineering/06_RBAC_PERMISSION_MATRIX.md`
5. `docs/engineering/P0_B_DESIGN_CONSISTENCY_MATRIX.md`
6. `docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md`
7. `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`
8. `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_HOLD_REMEDIATION_REPORT.md`
9. `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md`
10. `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md`
11. 新增：`docs/audit/20261207/CONSTRUCTION_OWNER_DECISION_AUDIT_001.md`

---

## 10. 本轮禁止实施事项

- 不修改应用源代码、API、前端、Worker。
- 不新建/修改 ORM 或 Alembic 迁移。
- 不创建数据库角色、表、索引、函数或触发器。
- 不执行任何 DDL/DML。
- 不修改 Docker/Compose/生产配置。
- 不实施 B1/B2/B3。
- 不关闭 SCOPE-OPEN-01~05、PD/OI。
- 不把 T-410/T-449/T-450/T-451 标记 PASS。
- 不把 Design Gate 改为 PASS；不生成 B1 实施授权。

---

## 11. 结论

- 负责人已正式批准 AUDIT-D1 **方案 A**；方案 B 未批准。
- 设计文档已同步；实施仍 **BLOCKED**（AUDIT-D4）。
- Design Gate 仍为 **HOLD**；B1/B2/B3 均 **NOT AUTHORIZED**。
- 本轮只提交负责人决策记录与一致性修复，不进入下一阶段。
