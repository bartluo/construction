# GD06 452 条测试映射独立复核完成报告 001

> 任务：GD06-452-TEST-MAPPING-REVIEW-FIX-001（G0 静态设计审计）
> 审查基线：`7db3bd21fd5ccc2b49e034bc5994778452c20cc8`
> 002 版说明：`Supersedes 001 for current mapping review; 001 retained as historical snapshot.`

## 1. 完成范围

| 序号 | 事项 | 结果 |
|---|---|---|
| 1 | 452 条逐条复核记录 | 已完成（452/452） |
| 2 | 9 表覆盖三分类重建 | 已完成（DIRECT/SHARED/REFERENCE） |
| 3 | 安全类别去除标题关键词污染 | 已完成（改为断言/操作判定 + 人工归类） |
| 4 | 阶段归属与 B1 候选修正 | 已完成 |
| 5 | T-025~T-027 移除 period_closes 误归属 | 已完成 |
| 6 | T-449~T-452 设计依据修正（TTL-01 / AUDIT-01） | 已完成 |
| 7 | 静态校验器真实对账 | 已完成（gd06_validate_v2.py） |

## 2. 复核结论分布

| 复核结论 | 数量 |
|---|---|
| ACCEPT | 417 |
| CORRECT | 21 |
| REVIEW | 14 |

## 3. 关键修正

1. **取消 9 表全量强制归属**：T-001/003/004/005/009/010/011/012/013/251/398/399 由 DIRECT 降级为 SHARED 或仅验证共享机制；T-003/T-004 不覆盖任何表。
2. **T-006 改为 REVIEW**：断言对象为 WBS/任务（P1，非第一批 9 表），001 判 B1 YES 无依据。
3. **T-007 改为 API 层集成测试**：依据原始计划 §2 分层，不再视为纯 PostgreSQL 测试，B1 改为 NO。
4. **T-416~T-418 改为 REVIEW**：B1 上下文真实性断言与 P3 调拨函数断言混合，需拆分。
5. **T-449/T-450 指向 TTL-01；T-451/T-452 指向 AUDIT-01**；T-452（方案 B）明确不得进入 B1 YES。
6. **T-025~T-027 移除 period_closes**，改按 project_teams / user_roles 直接覆盖。

## 4. 覆盖缺口（002 核心发现）

- 9 张表中 DIRECT 直接覆盖为 0 的表：companies、users、roles、permissions、role_permissions、project_groups。
- 001 版把通用安全测试折算为 9 表各自直接覆盖，002 版不再重复计算。
- 因此当前 B1 范围审议不能以“9 表已全覆盖”为前提。

## 5. 未决与 REVIEW 条目

- `T-002` 项目隔离：断言依赖 WBS(P1)/ActualCost(P2)/采购单(P3)，非第一批 9 表可独立执行；001 标 B2 不准确。 设计依据无法定位到具体章节，标记 REVIEW。
- `T-006` 跨项目外键：断言对象为 WBS/任务（P1 业务表，不在第一批 9 表），001 直接判 B1 YES 无依据；需在 B1 范围审议中重新确认。 设计依据无法定位到具体章节，标记 REVIEW。
- `T-028` 不可变事实 UPDATE/DELETE 拒绝（R4-B02）：同时覆盖 actual_costs(P2)/stock_moves(P3)/audit_logs(B2)，跨阶段，不能在单一阶段完整执行。
- `T-036` 不可变事实权限（R5-B01）：actual_costs(P2) 与 stock_moves(P3) 跨阶段，需拆分或按 P3 整体执行。
- `T-046` 不可变事实权限逐表（R6-B01）：逐表覆盖 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2。
- `T-054` 不可变事实操作全面拒绝（R7-B01）：“A 类表”含 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2；001 标 B2 不准确。
- `T-203` GUC 篡改威胁模型（攻击者 cp_app + SET app.tenant_id=X）：威胁模型条目依赖 P3 调拨函数对象，静态审计与真实函数执行需分开。
- `T-409` 无 token：无 token 调用 P3 调拨函数返回 fail-closed 哨兵：上下文断言属 B1，函数对象属 P3，需拆分。
- `T-414` T1/TR1：EXECUTE 权限断言依赖 P3 函数 fn_transfer_has_completed_execution 的存在。
- `T-415` T1/TR1：PUBLIC/无授权角色调用 P3 函数，依赖 P3 对象。
- `T-416` T1/TR1 P1→P2，U3 有效 token：B1 上下文真实性与 P3 调拨函数 EXISTS 断言混合；建议拆为 B1 上下文测试 + P3 集成测试。
- `T-417` T1/TR9 P3→P4，U1 有效 token（仅 P1）：依赖 stock_transfers/函数（P3）且含 RLS DELETE 断言；跨阶段 REVIEW。
- `T-418` TR1 draft，EX1 completed：直接调用与 policy 内调用一致性依赖 P3 调拨表与函数；跨阶段 REVIEW。
- `T-452` 方案 B：BYPASSRLS 审计导出（未批准，条件测试）：HOLD-001 AUDIT-01 方案 B：未批准、延期，仅作条件测试；不得进入当前 B1 必须执行范围。

## 6. 执行与状态声明

| 项目 | 状态 |
|---|---|
| 测试执行 / 通过 / 失败 / 跳过 | 0 / 0 / 0 / 0 |
| NOT TESTED | 452 |
| GD-06 / GD-07 / Design Gate | DEFER / HOLD / HOLD |
| B1/B2/B3 | NOT AUTHORIZED |
| ORM/Alembic/DDL/DML | NOT AUTHORIZED |
| 真实 PG 业务表 | 0 |
| 项目负责人签署 | 待签署 |

本报告仅完成映射复核，**不代表 GD-06 已转批准，也不代表 B1 已获授权**。

