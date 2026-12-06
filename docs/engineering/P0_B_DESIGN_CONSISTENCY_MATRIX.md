# P0-B 跨文件一致性矩阵

> 核对范围：04 数据库设计 / 05 数据字典 / 06 RBAC / 08 成本规则 / 14 Backlog。状态：PASS=一致；REVISE=修订后一致；OPEN=未决。

| 检查项 | 数据库设计 | 数据字典 | RBAC | 成本规则 | Backlog | 结果 |
|---|---|---|---|---|---|---|
| 租户模型（companies.id=tenant_id） | 04 §4.1 ACCEPTED | 05 §2/§3.1 | 06 §1（单租户） | 08 §1（tenant_id 幂等） | 14 CORE-04 | PASS |
| 项目模型（project_id 必填/复合键） | 04 §4.2/§6 | 05 §2 总表 | 06 §2/§6 | 08 归集矩阵（WBS/项目必填） | 14 CORE-06 | PASS |
| 表类型分类 | 04 §4.2 | 05 §2 总表+逐表 | - | - | 14 CORE-04 验收引用 | PASS |
| 复合外键 | 04 §6 | 05 各表外键 | - | - | 14 CORE-04 验收 | PASS（设计层） |
| RLS | 04 §5 | 05 表类型 | 06 §9 | - | 14 CORE-08 | PASS（设计层；真实测试 NOT TESTED） |
| 连接池上下文 | 04 §5.3 | - | 06 §9-5 | - | 14 CORE-08 | PASS（设计层） |
| 项目成员（project_teams） | 04 §6.3 | 05 §3.6 | 06 §2 权威规则 | - | 14 CORE-06 | PASS |
| 角色授权（user_roles） | 04 §6.3 | 05 §3.3 | 06 §2 | - | 14 CORE-07 | PASS |
| 供应商范围 | 04 §4.3/§5.2 | 05 §3.2/§6.1 | 06 §2-7/§5.2 | - | 14 CORE-07/供应商依赖 | PASS |
| ActualCost | 04 §6.2 示例 | 05 §5.5 | 06 权限 `cost:actual_cost:*` | 08 §3 | 14 CORE-04/05（P2 归集） | PASS |
| 幂等键 | 04 §3/§6.2 | 05 §5.5 | - | 08 §3.1 | 14 CORE-10 | PASS（统一 `(tenant_id,idempotency_key)`） |
| 冲正 | 04 §9 生命周期 | 05 §5.5 reversal_of_id | 06 reverse 动作 | 08 §4 | 14 CORE-05（P2） | PASS |
| 库存计价 | - | 05 §7.4 unit_cost | - | 08 §6.2 | 14 P3-MAT | OPEN（待决策） |
| 月结 | 04 §8 事务边界 | 05 §3.15 状态 | 06 `cost:period:close/reopen` | 08 §5 | 14 CORE-12（P2） | PASS（状态机统一） |
| DocumentSequence | 04 §3 | 05 §3.10 | - | - | 14 CORE-10 | PASS（NULLS NOT DISTINCT） |
| P0 任务状态 | - | - | - | - | 14 §1 DONE/TODO | PASS（P0-A 同步） |
| 权限命名 | - | - | 06 §3/§5.1 | 08（引用 cost 权限） | 14 CORE-07 | PASS（统一 module:resource:action） |
| 职责分离 | - | - | 06 §7 | 08 §4（冲正审批） | 14 CORE-07 | PASS |
| 数据范围 vs 业务约束 | - | - | 06 §6 | 08 §5.2 | - | PASS |

## 结论

五份文件的核心设计已对齐。设计层一致性 PASS；涉及真实数据库行为的项（RLS、复合外键、幂等并发、月结并发）标记 **NOT TESTED**，其测试计划见 `P0_B_DESIGN_REVIEW_TEST_PLAN.md`，不属于本阶段已完成验证。
