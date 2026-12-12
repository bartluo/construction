# GD06 452 条测试覆盖缺口报告 003

> **Supersedes 002 for current mapping review; 001 and 002 retained as historical snapshots.**
>
> 本报告全部数字由 `gd06_mapping_tool_v3.py` 从 003 矩阵真实计算，未抄写 001/002 版数字。
> 本轮修复前基线：`bdc035cf2150a4825ff5a6cfa8bb1ed77f9c7a3f`；上一轮基线：`7db3bd21fd5ccc2b49e034bc5994778452c20cc8`。
> 本报告为静态设计审计结论，**不执行任何测试**，不构成 B1 授权。

## 1. 阶段分布

| 阶段 | 数量 |
|---|---|
| B1 | 28 |
| B2 | 84 |
| P2 | 121 |
| P3 | 205 |
| REVIEW | 14 |

## 2. B1 候选分布

| B1 候选 | 数量 |
|---|---|
| YES | 27 |
| NO | 417 |
| REVIEW | 8 |

## 3. 测试类型分布

| 测试类型 | 数量 |
|---|---|
| 安全审计 | 1 |
| 并发测试 | 30 |
| 权限负向测试 | 98 |
| 真实 PostgreSQL 测试 | 307 |
| 集成测试（API 层） | 2 |
| 静态检查 | 14 |

## 4. 19 类安全基线统计

| 序号 | 安全类别 | 主类别测试数 | 次类别测试数 | 覆盖测试数 |
|---|---|---|---|---|
| 1 | PostgreSQL 角色属性 | 1 | 0 | 1 |
| 2 | NOBYPASSRLS/BYPASSRLS | 1 | 2 | 3 |
| 3 | RLS | 49 | 8 | 57 |
| 4 | FORCE ROW LEVEL SECURITY | 0 | 2 | 2 |
| 5 | 租户隔离 | 32 | 13 | 45 |
| 6 | 项目隔离 | 39 | 27 | 66 |
| 7 | 事务上下文真实性 | 4 | 14 | 18 |
| 8 | 上下文 token | 16 | 10 | 26 |
| 9 | 连接池复用与污染 | 1 | 1 | 2 |
| 10 | 复合外键 | 19 | 15 | 34 |
| 11 | 唯一键/NULLS NOT DISTINCT | 10 | 9 | 19 |
| 12 | GRANT/REVOKE | 15 | 11 | 26 |
| 13 | SECURITY DEFINER | 6 | 2 | 8 |
| 14 | 固定 search_path | 0 | 1 | 1 |
| 15 | 函数 EXECUTE 权限 | 24 | 9 | 33 |
| 16 | fail-closed | 6 | 10 | 16 |
| 17 | 触发器/数据库不变量 | 154 | 73 | 227 |
| 18 | 审计/幂等 | 52 | 51 | 103 |
| 19 | RBAC/权限边界 | 2 | 2 | 4 |
| 20 | （不适用：NONE） | 21 | 0 | 0 |

### 4.1 安全类别互斥性修复（002 → 003）

| 检查项 | 002 版 | 003 版 |
|---|---|---|
| 适用类别与不适用类别重叠的测试数 | 17 | 0 |
| 不适用集合与适用集合并集不等于 19 类的测试数 | 11 | 0 |
| 主类别为 NONE 且不适用集合非全部 19 类的测试数 | 0 | 0 |
| 主类别 / 次类别含 19 类之外取值的测试数 | 0 | 0 |

002 版存在重叠的测试编号（003 已全部修复）：T-001、T-002、T-004、T-008、T-009、T-010、T-014、T-025、T-026、T-027、T-028、T-203、T-414、T-416、T-417、T-449、T-450。

## 5. 第一批 9 张表逐表覆盖统计

> 只有 DIRECT 列计入“逐表直接覆盖”。SHARED 为共享安全机制覆盖，单独统计，不得折算为 9 张表各自的直接覆盖。

| 表 | DIRECT | SHARED | REFERENCE | 真实PG | 静态 | 权限负向 | 专项RLS | 无上下文 | 跨租户负向 | 跨项目负向 | 复合FK | 唯一键 | 权限边界 | 未覆盖设计不变量 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| companies | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 租户根实体主键、公司编码租户内唯一、租户 RLS 隔离、禁止跨租户引用 |
| users | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 用户归属租户、登录标识租户内唯一、离职禁用、租户 RLS |
| roles | 0 | 10 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 角色码租户内唯一、系统角色禁删、租户 RLS |
| permissions | 0 | 10 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 权限码唯一、权限-角色绑定完整性、租户 RLS |
| role_permissions | 0 | 10 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 复合主键 (role_id, permission_id)、级联删除、租户一致性 |
| project_groups | 0 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 项目组归属公司、组内项目唯一、项目组范围 RLS |
| projects | 1 | 10 | 3 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | project_id 生成列恒等 id、项目归属组/公司、状态机、项目 RLS |
| project_teams | 2 | 10 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 同一时间仅一条有效任职、left_at 触发器、成员唯一 |
| user_roles | 2 | 10 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | scope_end 过期过滤、授予唯一、离项撤销项目角色 |

## 6. 9 张表覆盖测试明细

| 表 | DIRECT 测试编号 | SHARED 测试编号 | REFERENCE 测试编号 |
|---|---|---|---|
| companies | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | 无（0） |
| users | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | 无（0） |
| roles | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | T-007 |
| permissions | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | T-007 |
| role_permissions | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | T-007 |
| project_groups | 无（0） | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | 无（0） |
| projects | T-014 | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | T-002、T-006、T-008 |
| project_teams | T-025、T-026 | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | 无（0） |
| user_roles | T-026、T-027 | T-001、T-005、T-009、T-010、T-011、T-012、T-013、T-251、T-398、T-399 | T-007、T-025 |

## 7. 跨阶段 REVIEW 清单

| 测试编号 | 测试名称 | 阶段 | B1 候选 | 依赖约束 | 复核说明 |
|---|---|---|---|---|---|
| T-002 | 项目隔离 | REVIEW | NO | 依赖 P1 WBS + P2 actual_costs + P3 purchase_orders | 断言依赖 WBS(P1)/ActualCost(P2)/采购单(P3)，非第一批 9 表可独立执行；001 标 B2 不准确。 设计依据无法定位到具体章节，标记 REVIEW。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-006 | 跨项目外键 | REVIEW | REVIEW | 依赖 P1 WBS/任务表（非第一批 9 表） | 断言对象为 WBS/任务（P1 业务表，不在第一批 9 表），001 直接判 B1 YES 无依据；需在 B1 范围审议中重新确认。 设计依据无法定位到具体章节，标记 REVIEW。 |
| T-028 | 不可变事实 UPDATE/DELETE 拒绝（R4-B02） | REVIEW | NO | 跨阶段或对象不唯一，需人工确认 | 同时覆盖 actual_costs(P2)/stock_moves(P3)/audit_logs(B2)，跨阶段，不能在单一阶段完整执行。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-036 | 不可变事实权限（R5-B01） | REVIEW | NO | 跨阶段或对象不唯一，需人工确认 | actual_costs(P2) 与 stock_moves(P3) 跨阶段，需拆分或按 P3 整体执行。 |
| T-046 | 不可变事实权限逐表（R6-B01） | REVIEW | NO | 跨阶段或对象不唯一，需人工确认 | 逐表覆盖 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2。 |
| T-054 | 不可变事实操作全面拒绝（R7-B01） | REVIEW | NO | 跨阶段或对象不唯一，需人工确认 | “A 类表”含 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2；001 标 B2 不准确。 |
| T-203 | GUC 篡改威胁模型（攻击者 cp_app + SET app.tenant_id=X） | REVIEW | NO | 跨阶段或对象不唯一，需人工确认 | 威胁模型条目依赖 P3 调拨函数对象，静态审计与真实函数执行需分开。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-409 | 无 token | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | 无 token 调用 P3 调拨函数返回 fail-closed 哨兵：上下文断言属 B1，函数对象属 P3，需拆分。 |
| T-414 | T1/TR1 | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | EXECUTE 权限断言依赖 P3 函数 fn_transfer_has_completed_execution 的存在。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-415 | T1/TR1 | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | PUBLIC/无授权角色调用 P3 函数，依赖 P3 对象。 |
| T-416 | T1/TR1 P1→P2，U3 有效 token | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | B1 上下文真实性与 P3 调拨函数 EXISTS 断言混合；建议拆为 B1 上下文测试 + P3 集成测试。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-417 | T1/TR9 P3→P4，U1 有效 token（仅 P1） | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | 依赖 stock_transfers/函数（P3）且含 RLS DELETE 断言；跨阶段 REVIEW。 002 版不适用类别与适用类别重叠，003 按互斥规则重算。 |
| T-418 | TR1 draft，EX1 completed | REVIEW | REVIEW | 依赖 P3 fn_transfer_has_completed_execution / stock_transfers | 直接调用与 policy 内调用一致性依赖 P3 调拨表与函数；跨阶段 REVIEW。 |
| T-452 | 方案 B：BYPASSRLS 审计导出（未批准，条件测试） | REVIEW | NO | 方案 B 未批准（延期）；仅条件测试，禁止进入当前 B1 | HOLD-001 AUDIT-01 方案 B：未批准、延期，仅作条件测试；不得进入当前 B1 必须执行范围。 |

## 8. 与 001 / 002 版差异

| 维度 | 001 版 | 003 版 |
|---|---|---|
| B1 阶段条数 | 32 | 28 |
| B2 阶段条数 | 88 | 84 |
| REVIEW 条数 | 0 | 14 |
| B1 候选 YES | 29 | 27 |
| B1 候选 REVIEW | 33 | 8 |
| 被计入第一批 9 表覆盖的测试数 | 36 | DIRECT 4 / SHARED 10 / REFERENCE 5 |
| 标注 RLS 类别的测试数 | 107 | 57 |
| 安全类别适用/不适用重叠条数 | 未校验 | 002 版 17 → 003 版 0 |

## 9. 覆盖缺口结论

1. 第一批 9 张表中，**DIRECT 直接覆盖为 0** 的表共 6 张：companies、users、roles、permissions、role_permissions、project_groups。
2. 9 张表的直接覆盖测试仅来自：projects（T-014）；project_teams（T-025、T-026）；user_roles（T-026、T-027）。
3. 001 版把通用 RLS/租户/项目隔离测试计入全部 9 张表，导致逐表覆盖数量被高估；002 版将这些测试降级为 SHARED_SECURITY_MECHANISM，不证明逐表独立覆盖。
4. 跨阶段 REVIEW 14 条，需在 B1 范围审议中确认拆分方式（尤其 T-416~T-418 的 B1 上下文断言与 P3 调拨函数断言）。
5. T-452（AUDIT-01 方案 B）未获批准，不得进入当前 B1 必须执行范围；T-451（方案 A）保持待审议候选。
6. 002 版安全类别不适用集合按“未命中关键词”计算，导致 17 条记录出现适用与不适用重叠；003 版改为按最终适用集合（主类别 + 次类别）求补集，冲突为 0。

## 10. 执行状态声明

| 项目 | 状态 |
|---|---|
| 测试执行 / 通过 / 失败 / 跳过 | 0 / 0 / 0 / 0 |
| NOT TESTED | 452 |
| 真实 PostgreSQL 业务表 | 0 |
| GD-06 / GD-07 | DEFER / HOLD |
| B1/B2/B3 | NOT AUTHORIZED |

