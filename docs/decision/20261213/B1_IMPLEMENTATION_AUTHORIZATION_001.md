# B1 实施授权记录 001（P0-B1-EXECUTION-001）

> **状态声明（2026-12-14 纠偏，`B1-GOVERNANCE-CORRECTION-001`）：** 本文件此前记录的"项目负责人正式授权"**无法核实**——仓库中不存在可核实的 B1 正式授权原始记录（无签署凭证、无审批编号、无授权日期原始凭据）。项目负责人要求加快开发**不构成**数据库实施授权。故本文件当前状态为 **`NOT VERIFIED / NOT AUTHORIZED`**，签署凭证继续为 `PENDING`。此前的数据库实施（提交 `ed1937d`）**发生在授权依据尚未核实的情况下**，属于已执行但未获核实授权的实施，详见 `docs/reports/B1_GOVERNANCE_CORRECTION_001_REPORT.md`。

| 项 | 内容 |
|---|---|
| 授权编号 | `B1-EXEC-AUTH-001`（**仅为记录标识，不代表已核实授权**） |
| 关联任务 | `P0-B1-EXECUTION-001`：数据库基础实施与首批业务表落地 |
| 授权对象 | 项目负责人（owner） |
| 授权状态 | **`NOT VERIFIED / NOT AUTHORIZED`**（2026-12-14 纠偏） |
| 签署凭证 | **PENDING（待补）**；不存在签署凭证、审批编号或审批日期 |
| 执行方 | 编码代理（AI） |
| 生效范围 | **无**（未核实授权，不产生任何有效实施授权范围） |

## 1. 历史记录与纠偏说明

### 1.1 原始记录（历史事实，保留不改写）

此前的记录称：项目负责人于 2026-12-13 会话中声明"我现在正式授权"，并经三项范围确认问答确认授权范围（完整任务范围；GD-06/GD-07/G0 保持原状态；会话授权 + 签署凭证 `PENDING`）。

### 1.2 纠偏结论（2026-12-14）

上述会话内容**无法作为可核实的正式授权原始记录**：

- 不存在签署凭证、审批编号、审批日期等可核实证据；
- 项目记录此前明确记载：B1/B2/B3 = `NOT AUTHORIZED`；ORM/Alembic = `NOT AUTHORIZED`；DDL/DML = `NOT AUTHORIZED`；GD-06 = `DEFER`；GD-07 = `HOLD`；G0/Design Gate = `HOLD`；
- 用户要求"加快开发"**不得**被解释为数据库实施授权。

因此本授权记录状态更正为 **`NOT VERIFIED / NOT AUTHORIZED`**；签署凭证继续为 **`PENDING`**。

### 1.3 实施与授权的时间关系（如实记录）

数据库实施（提交 `ed1937d99d2151120af958b90eee2f8152b3e68c`）**已在授权依据尚未核实的情况下执行**。这是既成事实，作为技术成果与审计证据保留，但**不得表述为已获授权、正式验收或可部署**。历史事实不删除、不改写，也不补充任何伪造的审批证据。

## 2. 若未来获得正式授权，拟议实施范围（仅作参照，当前无效）

> 以下内容仅保留为将来正式授权时的范围草案参照，**在授权核实之前不构成任何实施许可**。

1. **数据库基础设施**：PostgreSQL 16 连接、SQLAlchemy 2 异步会话、Alembic 迁移环境、连接生命周期、测试数据库隔离、迁移 upgrade/downgrade 循环验证、数据库权限与安全配置的基础验证。
2. **首批九张表**（名称与迁移顺序固定，不得增删或调序）：
   `companies → users → roles → permissions → role_permissions → project_groups → projects → project_teams → user_roles`。
   字段、主键、唯一约束、复合外键、生成列、部分唯一索引以 `04_DATABASE_DESIGN.md`、`05_DATA_DICTIONARY.md` 已批准设计为准。
3. **RLS 与数据库权限**（以真实 PostgreSQL 验证，不得以静态 SQL 检查代替）：
   租户隔离、无上下文 fail-closed、跨租户 0 行、`cp_app` 授权边界、`companies` 租户 RLS、库存表项目级 RLS 的设计边界（仅记录边界，不实施库存表）。
4. **RLS 所依赖的上下文真实性基础设施**（`04_DATABASE_DESIGN.md` §5.3.1 已给出明确 DDL）：
   `security` schema、`security.app_context_secrets`、`security.app_contexts`、`public.fn_context_open`、`security.fn_context_token`、`security.fn_current_context`、`public.fn_current_*`、`public.fn_context_close`。

## 3. 禁止事项（持续有效）

- 在授权核实之前，不得新增业务 ORM、业务 Alembic Migration、业务表，不得执行新的 DDL/DML。
- 不得向共享、测试以外或生产数据库应用本轮迁移。
- 不得创建 B2/B3 业务表；不得批准 B2/B3。
- 不得修改 RLS 与数据库角色以扩大权限。
- 不得自行关闭 GD-06、GD-07、G0/Design Gate。
- 不得恢复 `project_teams.role_id`；FK-05 维持 `REMOVED` 且编号不复用。
- 不得实现未批准的 `trg_user_roles_active_membership`、`trg_pt_leave_revoke` 及指向 `project_teams` 的三列普通复合外键（D-10 第 ④ 项：有效成员关系校验机制须独立审议）。
- 不得创建 `cp_audit_ro` 角色 DDL（`CP_AUDIT_ROLE_ACCESS_DECISION.md` AUDIT-D4 = IMPLEMENTATION BLOCKED）；方案 B 仍未批准。
- 不得删除或改写已提交的历史代码与迁移；不得擅自执行 downgrade 或破坏性回滚。
- 不得伪造签名、审批时间、审批编号或授权记录。

## 4. 与既有决策的关系

- 本记录**不改变** GD-06（`DEFER`）、GD-07（`HOLD`）、G0/Design Gate（`HOLD`）的状态。
- 本记录**不构成** B2/B3 授权，不构成库存表、调拨表实施授权。
- 本记录**不关闭** SCOPE-OPEN-01~05，不改变其非 CLOSED 状态。
- 本记录**不改变** 452 条正式测试的 `NOT TESTED` 状态。

## 5. 证据与追溯

- 本轮纠偏报告：`docs/reports/B1_GOVERNANCE_CORRECTION_001_REPORT.md`（含数据库现状只读核查结果）。
- 实施交付报告：`docs/reports/P0_B1_DATABASE_IMPLEMENTATION_001_REPORT.md`（已加注"授权未核实"状态声明）。
- 签署凭证补齐后，由项目负责人补填本表"签署凭证"栏；执行方不得代填。在签署凭证补齐并经核实之前，本记录状态保持 `NOT VERIFIED / NOT AUTHORIZED`。
