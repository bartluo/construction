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

## Round 4 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| plant_hours 复合外键（R4-B01） | §6.3/§6.5 `(tenant_id, plant_id)`→plants | §8.2 同步 | - | - | - | REVISE→PASS（无效三列 FK 已移除，无残留） |
| 不可变事实权限矩阵（R4-B02） | §5.1.1 REVOKE UPDATE/DELETE + 触发器 | §7.5 stock_moves 不可变标注 | - | §3.3 只追加 | - | REVISE→PASS（设计层；权限测试 NOT TESTED） |
| 仓库与项目归属（R4-I01） | §6.6 公司仓/项目仓 + 触发器 | §7.3~§7.6 同步 | - | §6.1 调拨不产生成本 | - | REVISE→PASS（设计层；触发器测试 NOT TESTED） |
| ActualCost 跨行冲正（R4-B05） | §5.1.1 不可变 | §5.5 FK+部分唯一索引 | - | §3.3 FK+触发器 | - | REVISE→PASS（设计层；并发测试 NOT TESTED） |
| 全量 FK 静态核验（R4-I02） | §6.5 36 条映射 | §10 被引用唯一键总表 | - | - | - | PASS（静态核验） |
| Backlog DAG | - | - | - | - | §1 DAG 无环 | PASS |

## Round 5 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 不可变事实权限矩阵（R5-B01） | §5.1.1 逐表矩阵 + §5.1.2 字段白名单 + §5.1.3 迁移边界 | §7.5 stock_moves 不可变 | - | §3.3 只追加 | P0-CORE-08/09 | REVISE→PASS（设计层；权限测试 NOT TESTED） |
| §5.2.4 与 §5.1.1 权限冲突（R5-B01） | §5.2.4 改为逐表引用，无"全部业务表 DML" | - | - | - | - | REVISE→PASS |
| 仓库/采购/领料/调拨归属（R5-I01） | §6.6 闭环 + 触发器 | §7.3~§7.6、§7.5.1 stock_transfers | - | §6.1 调拨不产生成本 | P3-MAT-07/08 | REVISE→PASS（设计层；触发器测试 NOT TESTED） |
| ActualCost 字段统一（R5-B05） | §5.1.1 不可变 | §5.5 派生说明 | - | §3.1.1 字段定义表 + §3.1.2 CHECK + §3.6.1 幂等 | P2-COST-05/06 | REVISE→PASS（设计层；并发测试 NOT TESTED） |
| 全量 FK 审计（R5-I02） | §6.5 39 条 | §10 被引用唯一键 | - | - | P3-MAT-08 | PASS（静态核验） |

## Round 6 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 不可变事实逐表权限（R6-B01） | §5.1.1 20 行矩阵 + §5.1.2 白名单/状态转换 + §5.1.3 迁移边界 | §3.14 事件表字段 | - | - | P0-CORE-08/09 | REVISE→PASS（设计层；权限/触发器测试 NOT TESTED） |
| 调拨模型重建（R6-I01） | §6.6.4 方案比较+调拨单/明细+配对流水；§6.6.5 T4 完整触发器+约束 | §7.5.1/§7.5.2、§7.5 调拨字段 | - | §6.1 调拨不产生成本 | P3-MAT-07 | REVISE→PASS（设计层；调拨测试 NOT TESTED） |
| ActualCost 幂等标识（R6-B05） | §6.5 FK | §5.5 字段 | - | §3.2 标识关系 + §3.6 多原事实锁顺序 | P2-COST-05/06 | REVISE→PASS（设计层；并发测试 NOT TESTED） |
| 全量 FK 审计（R6-I02） | §6.5 46 条 | §10 被引用唯一键 | - | - | P3-MAT-07/08 | PASS（静态核验 46/46） |

## Round 7 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 不可变事实权限含 TRUNCATE/REFERENCES/TRIGGER（R7-B01） | §5.1.1 七列矩阵 | §3.14 事件表 | - | - | P0-CORE-08/09 | REVISE→PASS（设计层；权限测试 NOT TESTED） |
| 调拨执行记录模型（R7-I01） | §6.6.4 方案 B + §6.6.5 完整触发器 | §7.5.3 执行记录 | - | - | P3-MAT-07 | REVISE→PASS（设计层；调拨测试 NOT TESTED） |
| 多原事实冲正请求模型（R7-B05） | §6.5 冲正 FK | §5.5.1 请求主/明细表 | - | §3.8 方案 B | P2-COST-05/06 | REVISE→PASS（设计层；并发测试 NOT TESTED） |
| 全量 FK 审计（R7-I02） | §6.5 **56 条** | §10 被引用唯一键 | - | - | P3-MAT-07/08 | PASS（静态核验 56/56） |

## Round 8 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 事件触发器闭环（R8-B01） | §5.1.2 两函数含完整状态机/主体字段/转换/并发 | §3.14 事件表字段 | - | - | P0-CORE-08/09 | REVISE→PASS（设计层；NOT TESTED） |
| 调拨事务模型（R8-I01） | §6.6.4 方案 A（无循环引用）+ §6.6.5 单向 FK + DEFERRABLE 约束触发器 | §7.5.3 精简执行记录 | - | - | P3-MAT-07 | REVISE→PASS（设计层；NOT TESTED） |
| ActualCost 三层冲正（R8-B05） | §6.5 冲正 FK | §5.5/§5.5.1 去部分唯一索引 | - | §3.2/§3.3/§3.5/§3.6.1 统一三层幂等 | P2-COST-05/06 | REVISE→PASS（设计层；NOT TESTED） |
| 全量 FK 审计（R8-I02） | §6.5 **54 条**（删除 2 条循环 FK） | §10 唯一键总表 | - | - | P3-MAT-07 | PASS（静态核验 54/54，循环引用 0） |

## Round 9 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 事件重试状态机（R9-B01） | §5.1.2 pending→pending 重试 + last_error + 条件 UPDATE 并发协议 | §3.14 last_error/retry_count 字段 | - | - | P0-CORE-08/09 | REVISE→PASS（设计层；NOT TESTED） |
| 调拨事务顺序（R9-I01） | §6.6.4 pending execution 先于流水 + T7 提交边界触发器 | §7.5.3 字段统一 status | - | - | P3-MAT-07 | REVISE→PASS（设计层；NOT TESTED） |
| 冲正 FK 闭环（R9-B05） | §6.5 补 reversal_request_id FK | §5.5.1 | - | §3.3/§3.8 + 两触发器注册 | P2-COST-05/06 | REVISE→PASS（设计层；NOT TESTED） |
| 全量 FK 审计（R9-I02） | §6.5 **55 条**（新增 1 条冲正请求 FK） | §10 | - | - | P3/P2 | PASS（静态核验 55/55） |

## Round 10 增补

| 检查项 | 04 | 05 | 06 | 08 | 14 | 结果 |
|---|---|---|---|---|---|---|
| 执行记录跨单据约束（R10-I01-A） | §6.5 三列复合 FK + lines UNIQUE | §7.5.2 复合唯一键 | - | - | P3-MAT-07 | REVISE→PASS（设计层；NOT TESTED） |
| 调拨三表 RLS（R10-I01-B） | §6.6.4 完整 CREATE POLICY + SECURITY DEFINER 辅助函数 | §7.5 表类型 | - | - | P3-MAT-07 | REVISE→PASS（设计层；NOT TESTED） |
| pending 生命周期（R10-I01-C） | §6.6.4 模型 B + T7 提交边界（INSERT/UPDATE） | §7.5.3 | - | - | P3-MAT-07 | REVISE→PASS（设计层；NOT TESTED） |
| 冲正项目一致性（R10-B05） | §6.5 补 request_lines.project_id FK | §10 | - | 新增 fn_check_reversal_fact_project + 注册 | P2-COST-05/06 | REVISE→PASS（设计层；NOT TESTED） |
| Outbox 领取协议（R10-B01） | §5.1.2 claim_token/lease_until + SKIP LOCKED | §3.14 新字段 | - | - | P0-CORE-09 | REVISE→PASS（设计层；NOT TESTED） |
| 全量 FK 审计（R10） | §6.5 **56 条** | §10 | - | - | P2/P3 | PASS（静态核验 56/56） |

---

## Round 11 增补（Critical Defect Closure）

| 一致性项 | 04_DATABASE_DESIGN | 05_DATA_DICTIONARY | 06_RBAC | 08_COST | 14_BACKLOG | 状态 |
|---|---|---|---|---|---|---|
| Outbox claim 与触发器冲突（R11-B01） | §5.1.2 fn_check_outbox_status_update() 重写：区分领取/重试/终态 | §3.14 加 R11 触发器说明 | - | - | - | **DEFECT→FIXED**（设计层；NOT TESTED） |
| Outbox 四种 SQL 并发安全 | §5.1.2 领取/成功/失败/过期重领 SQL + 并发时序表 | 同上 | - | - | - | **DEFECT→FIXED**（设计层；NOT TESTED） |
| 调拨三表 RLS 修复（R11-I01） | §6.6.4 transfers INSERT/UPDATE/WITH CHECK/DELETE 全量补齐 + lines UPDATE 补项目范围 + executions 新增 UPDATE policy | - | - | - | P3-MAT-07 | **DEFECT→FIXED**（设计层；NOT TESTED） |
| SECURITY DEFINER 信任边界 | §6.6.4 加强：GUC 可伪造但应用连接是可信服务端 + 连接池清理 + cp_app 不暴露 | - | - | - | - | **DEFECT→FIXED**（设计层；NOT TESTED） |
| T7 延迟触发器修复（R11-I02） | §6.6.5 fn_check_execution_completion 改用数据库当前状态查询，不依赖 NEW 镜像 | - | - | - | P3-MAT-07 | **DEFECT→FIXED**（设计层；NOT TESTED） |
| fn_check_move_project 项目链闭环 | §6.6.5 补 transfer_out/in 项目=source/target_project + 批次项目链四向校验 | - | - | - | P3-MAT-07 | **DEFECT→FIXED**（设计层；NOT TESTED） |
| ActualCost 四层关系闭合（R11-B05） | §6.5 补 reversal_of_id 自引用 FK + 新增 fn_check_reversal_line_alignment 双向闭合触发器 + 事务顺序说明 | - | - | §3.3 引用 | P2-COST-05/06 | **DEFECT→FIXED**（设计层；NOT TESTED） |
| 全量 FK 审计（R11） | §6.5 **57 条**（新增 reversal_of_id 自引用 FK） | §10 | - | - | P2/P3 | PASS（静态核验 57/57） |
| Outbox 状态转换表 | §5.1.2 含领取操作的完整状态转换说明 | §3.14 | - | - | P0-CORE-09 | PASS |
| 调拨 source/target 项目链 | §6.6.4 RLS + §6.6.5 fn_check_move_project 双重证明 | - | - | - | P3-MAT-07 | PASS |
| FK↔唯一键总表 | §6.5 57 条与 §10 唯一键总表交叉核验 | §10 | - | - | - | PASS |
| Backlog 无循环 | - | - | - | - | §1 | PASS |
| PD-06/11/12/13 保持 OPEN | - | - | - | - | - | PASS |
