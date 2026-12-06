# P0-B 跨文件一致性矩阵（Round 3）

> 状态含义：PASS=一致；REVISE=Round 3 已修订并一致；OPEN=未决（业务决策）；NOT TESTED=仅设计层，未执行真实测试。
> 核对范围：04 / 05 / 06 / 08 / 14。

| 检查项 | 数据库设计 | 数据字典 | RBAC | 成本规则 | Backlog | 结果 |
|---|---|---|---|---|---|---|
| 租户模型（companies.id=tenant_id） | 04 §4.1 | 05 §3.1 | 06 §1 | 08 §1 | 14 CORE-04 | PASS |
| 表类型唯一分类 | 04 §4.2 | 05 §2（唯一分类） | - | - | 14 CORE-04 | REVISE→PASS（B03） |
| project_id=id 生成列 | 04 §6.2 | 05 §3.5 | - | - | 14 CORE-06 | REVISE→PASS（B01） |
| 复合外键目标唯一键 | 04 §6.5 | 05 §10 | - | - | 14 CORE-04 | REVISE→PASS（B01/I05） |
| RLS 策略（四命令/组合） | 04 §5.2 | 05 §2 | 06 §9 | - | 14 CORE-08 | REVISE→PASS（B02；真实测试 NOT TESTED） |
| 连接池上下文 | 04 §5.3 | - | 06 §9 | - | 14 CORE-08 | PASS（设计层） |
| 项目成员（project_teams 历史） | 04 §6.5 | 05 §3.6（部分唯一索引） | 06 §2 | - | 14 CORE-06 | REVISE→PASS（I03） |
| 角色授权（user_roles 有效任职） | 04 §6.5 | 05 §3.6.1 | 06 §2 | - | 14 CORE-07 | REVISE→PASS（I04；触发器 NOT TESTED） |
| 供应商依赖（P0 internal / P3 扩展） | 04 §4.3 | 05 §3.2 | 06 §5.2 | - | 14 §1 | REVISE→PASS（B04） |
| 原子权限点 | - | - | 06 §5.1 | 08（引用 cost 权限） | 14 CORE-07 | REVISE→PASS（I01） |
| 通配符规则 | - | - | 06 §3.1 | - | 14 CORE-07 | REVISE→PASS（I02） |
| 期间权限拆分 | - | - | 06 §3/§5.1 | 08 §5.2 | 14 CORE-07 | REVISE→PASS（B06） |
| ActualCost 幂等键 | 04 §6.2 | 05 §5.5 | 06 cost:actual_cost:* | 08 §3.2 | 14 CORE-04/10 | REVISE→PASS（B05） |
| ActualCost 冲正模型 | 04 §9 | 05 §5.5 | 06 reverse 动作 | 08 §3.5/§4 | 14 CORE-05（P2） | REVISE→PASS（B05/I07；并发 NOT TESTED） |
| 库存计价 | - | 05 §7.4 | - | 08 §6.2 | 14 P3-MAT | OPEN（PD-01） |
| 价税规则 | - | 05 §7.1 | - | 08 §6.3 | 14 P3-PROC | OPEN（PD-02/03） |
| 月结状态机 | 04 §8 | 05 §3.15 | 06 cost:period:* | 08 §5 | 14 CORE-12（P2） | REVISE→PASS（B06） |
| DocumentSequence | 04 §3 | 05 §3.10 | - | - | 14 CORE-10 | PASS |
| P0 任务状态 | - | - | - | - | 14 §1 | PASS（DONE/TODO） |
| Backlog 依赖图 | - | - | - | - | 14 §1 DAG | REVISE→PASS（I08，无循环） |

## 结论

Round 3 已修订的全部矛盾项标记 REVISE→PASS；设计层一致。真实数据库行为（RLS、复合外键、冲正并发、月结竞争、触发器）仍标记 **NOT TESTED**，测试计划见 `P0_B_DESIGN_REVIEW_TEST_PLAN.md`。
