# B1 实施授权记录 001（P0-B1-EXECUTION-001）

| 项 | 内容 |
|---|---|
| 授权编号 | `B1-EXEC-AUTH-001` |
| 关联任务 | `P0-B1-EXECUTION-001`：数据库基础实施与首批业务表落地 |
| 授权对象 | 项目负责人（owner） |
| 授权方式 | 项目负责人于 **2026-12-13** 会话中明确声明"我现在正式授权"，并经三项范围确认问答确认授权范围 |
| 签署凭证 | **PENDING（签署凭证待补）**，与 D-01/D-10/D-11/D-12 先例一致，不伪造编号、日期或审批流水 |
| 执行方 | 编码代理（AI） |
| 生效范围 | 见 §2 |

## 1. 授权内容

项目负责人于 2026-12-13 会话中正式授权执行 `P0-B1-EXECUTION-001`，覆盖范围经负责人逐项确认如下：

| 确认项 | 负责人选择 |
|---|---|
| 授权范围 | 完整任务范围：PostgreSQL 16 基础设施 + 首批九张表 + RLS/权限真实数据库验证（任务书第三部分 1/2/3 全部内容） |
| GD-06（DEFER）、GD-07（HOLD）、G0/Design Gate（HOLD）处理 | 保持原状态不变（不由执行方关闭或改写），负责人声明本轮 B1 实施不受其阻塞 |
| 签署凭证记录方式 | 会话授权 + 签署凭证 `PENDING`，不伪造编号/时间/审批流水 |

## 2. 授权实施范围（白名单）

1. **数据库基础设施**：PostgreSQL 16 连接、SQLAlchemy 2 异步会话、Alembic 迁移环境、连接生命周期、测试数据库隔离、迁移 upgrade/downgrade 循环验证、数据库权限与安全配置的基础验证。
2. **首批九张表**（名称与迁移顺序固定，不得增删或调序）：
   `companies → users → roles → permissions → role_permissions → project_groups → projects → project_teams → user_roles`。
   字段、主键、唯一约束、复合外键、生成列、部分唯一索引以 `04_DATABASE_DESIGN.md`、`05_DATA_DICTIONARY.md` 已批准设计为准。
3. **RLS 与数据库权限**（以真实 PostgreSQL 验证，不得以静态 SQL 检查代替）：
   租户隔离、无上下文 fail-closed、跨租户 0 行、`cp_app` 授权边界、`companies` 租户 RLS、库存表项目级 RLS 的设计边界（仅记录边界，不实施库存表）。
4. **RLS 所依赖的上下文真实性基础设施**（`04_DATABASE_DESIGN.md` §5.3.1 已给出明确 DDL）：
   `security` schema、`security.app_context_secrets`、`security.app_contexts`、`public.fn_context_open`、`security.fn_context_token`、`security.fn_current_context`、`public.fn_current_*`、`public.fn_context_close`。

## 3. 明确禁止事项（沿用任务书）

- 不得超出本授权范围；不得创建首批九表之外的业务表。
- 不得自行关闭 GD-06、GD-07、G0/Design Gate；不得批准 B2/B3。
- 不得把迁移成功等同于 RLS 安全验证成功。
- 不得使用超级用户权限掩盖应用账号权限问题；不得为通过测试而关闭 RLS 或降低权限约束。
- 不得恢复 `project_teams.role_id`；FK-05 维持 `REMOVED` 且编号不复用。
- 不得实现未批准的 `trg_user_roles_active_membership`、`trg_pt_leave_revoke` 及指向 `project_teams` 的三列普通复合外键（D-10 第 ④ 项：有效成员关系校验机制须独立审议）。
- 不得创建 `cp_audit_ro` 角色 DDL（`CP_AUDIT_ROLE_ACCESS_DECISION.md` AUDIT-D4 = IMPLEMENTATION BLOCKED）；方案 B 仍未批准。
- 不得伪造签名、审批时间、审批编号或授权记录；不得修改已批准决策 D-01、D-10、SCOPE-OPEN-01/02/05、PD-15、D-12 的实质内容。

## 4. 与既有决策的关系

- 本授权**不改变** GD-06（`DEFER`）、GD-07（`HOLD`）、G0/Design Gate（`HOLD`）的状态，仅声明其不阻塞本授权范围内的 B1 实施。
- 本授权**不构成** B2/B3 授权，不构成库存表、调拨表实施授权。
- 本授权**不关闭** SCOPE-OPEN-01~05，不改变其非 CLOSED 状态。
- 本授权**不改变** 452 条正式测试的 `NOT TESTED` 状态；本轮新增的 B1 实施验证测试为独立编号范围，另行记录于交付报告，不并入 452 条正式测试计数。

## 5. 证据与追溯

- 授权记录提交 SHA 与父提交 SHA 见交付报告 `docs/reports/P0_B1_DATABASE_IMPLEMENTATION_001_REPORT.md` §授权依据。
- 签署凭证补齐后，由项目负责人补填本表"签署凭证"栏；执行方不得代填。
