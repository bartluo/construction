# P0-B 跨文件一致性矩阵（Round 13 校准版）

> **Round 13 状态口径（权威，覆盖历史章节的旧状态词）**：
> - DESIGN_PASS=设计文档内证据链闭合且本轮重新核验过；
> - DESIGN_REVISED=本轮/前轮已按审查意见修订，待负责人验收；
> - NOT TESTED=仅静态设计层，未在真实 PostgreSQL 执行；
> - REVISE=仍需修订；HOLD=被外部决策/前置条件阻塞；OPEN=业务未决（见 P0_B_OPEN_DECISIONS）。
> 历史章节（Round 3~11）出现的 `FIXED`、`DEFECT→FIXED`、`REVISE→PASS` 为旧状态词，**自 Round 13 起一律以文末 Round 12/13 校准表为准**，不得再引用为验收结论。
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

> Round 11 表内"57 条 / 57/57"计数经 Round 13 重新清点为 **58 条**（见 Round 13 校准表 FK 行与 04 §6.5 R13 审计）；旧状态词 DEFECT→FIXED 按文首口径降级理解为 DESIGN_REVISED + NOT TESTED，不构成验收 PASS。

---

## Round 12 校准（设计修订 commit cbb1c57；报告 commit c948541）

| 一致性项 | 04 | 05 | 06 | 08 | 14 | R13 校准状态 |
|---|---|---|---|---|---|---|
| Outbox 领取不再强制 retry_count+1（R12 修复 R11 误拒） | §5.1.2 状态机分支重写 | §3.14 | - | - | P0-CORE-09 | DESIGN_REVISED + NOT TESTED |
| transfer_id 伪 WITH CHECK 约束移除，改 BEFORE UPDATE 不可变触发器 | §6.6.4/§6.6.5 fn_check_stl_immutable | - | - | - | P3-MAT-07 | DESIGN_REVISED + NOT TESTED |
| ste_update 补 TO cp_app（R12 部分修复，R13 全量补齐） | §6.6.4 | - | - | - | P3-MAT-07 | DESIGN_REVISED + NOT TESTED（R13 扩展为 10 policy 全 TO） |
| T7 延迟触发器改查数据库当前状态 + cancelled 零流水拒绝 | §6.6.5 fn_check_execution_completion | - | - | - | P3-MAT-07 | DESIGN_REVISED + NOT TESTED |
| fn_check_reversal_line_alignment 变量声明与孤立事实修复 | §6.6.x 触发器 | §5.5.1 | - | §3 | P2-COST-06 | DESIGN_REVISED + NOT TESTED（R13 再修唯一定位，见下） |
| Round 12 遗留：updated_at 列级授权冲突 | 四条 Worker SQL 显式写 updated_at 但 GRANT 仅 6 列 | - | - | - | - | **REVISE → R13 已修（DESIGN_REVISED + NOT TESTED）** |
| Round 12 遗留：租约仅查 IS NULL，可构造过期租约 | §5.1.2 旧触发器 | - | - | - | - | **REVISE → R13 已修** |
| Round 12 遗留：9 个 policy 中 8 个缺显式 TO 角色 | §6.6.4 | - | - | - | - | **REVISE → R13 已修** |

---

## Round 13 校准（基线 c948541；本轮修订，待负责人审查）

| 一致性项 | 04_DATABASE_DESIGN | 05_DATA_DICTIONARY | 06_RBAC | 08_COST | 14_BACKLOG | 状态 |
|---|---|---|---|---|---|---|
| Outbox 状态机（领取/失败/成功/dead/终态封锁） | §5.1.2 R13 增强触发器：lease>now()、首次领取/过期重领前置状态、终态 OLD claim 独立校验 | §3.14 字段定义一致 | - | - | R13-C02 | DESIGN_REVISED + NOT TESTED |
| Outbox 列级授权（updated_at 方案 B） | §5.1.2 新增 fn_set_outbox_updated_at 触发器；四条 SQL 删除显式 updated_at；cp_worker GRANT 维持 6 列；REVOKE UPDATE FROM PUBLIC/cp_app | - | §5.1.2 角色边界不冲突 | - | R13-C01 | DESIGN_REVISED + NOT TESTED |
| Outbox 租约校验（禁止过期/伪造租约） | §5.1.2 NEW.lease_until<=now() 拒绝；抢占保护；身份边界声明（DB 不能证明会话=token 持有者） | - | - | - | R13-C02 | DESIGN_REVISED + NOT TESTED |
| 调拨三表 RLS policy 角色范围 | §6.6.4 10 条 policy 全显式 TO：读 cp_app,cp_audit_ro；写 cp_app | §7.5 表类型 TENANT_LEVEL 一致 | - | - | R13-C03 | DESIGN_REVISED + NOT TESTED |
| 调拨三表 GRANT/REVOKE 全量矩阵 | §6.6.4 R13 三表×六角色矩阵；补 stock_transfers GRANT 块与 lines PUBLIC REVOKE | - | 与 §5.1 角色定义一致 | - | R13-C03 | DESIGN_REVISED + NOT TESTED |
| SECURITY INVOKER/RLS 跨项目可见性 | §6.6.4 R13 逐查询分析：批次/流水表现无 RLS；OR 策略单侧命中即可见；G1/G2 缺口 + 受控 DEFINER 预案 | - | - | §6.1 调拨不产生成本 | R13-C04 | DESIGN_REVISED + NOT TESTED；PD-15 **OPEN** |
| ActualCost 四层关系闭合 | §6.5/R13-B05：触发器改按共享 idempotency_key 精确定位 line；line_no 格式断言；UPDATE 分支键同值断言 | §5.5.1 两条 UNIQUE 与共享键规则一致 | - | §3.2 共享键、§3.6 锁顺序一致 | R13-C06 | DESIGN_REVISED + NOT TESTED |
| line_no / idempotency_key 唯一性 | 触发器论证 + 闭合证明表 | §5.5.1 UNIQUE(request_id,line_no)、UNIQUE(idempotency_key) | - | §3.2 键格式 reversal:{request_id}:{line_no} | R13-C06 | DESIGN_PASS（文档证据闭合）；真实约束 NOT TESTED |
| (request_id, original_fact_id) 重复明细 | 不新增 UNIQUE；PD-14 保持 OPEN | §5.5.1 无该唯一键 | - | §3.2 允许同来源行多 reversal | R13-C06 | **OPEN（PD-14）** |
| 冲正并发保护 | R13 锁对象=原事实行 FOR UPDATE、id 升序、ON CONFLICT DO NOTHING + 幂等读回 SQL | - | - | §3.6 同口径 | R13-C06 | DESIGN_REVISED + NOT TESTED |
| 全量 FK 逐条审计 | §6.5 R13 表：**58 条**，58 DESIGN_PASS / 0 UNKNOWN（静态）；U-01/U-02/U-03 发现项 | §10 补登 actual_costs UNIQUE(tenant_id,id) | - | - | R13-C05 | DESIGN_PASS（静态）；真实 PG 约束创建 NOT TESTED |
| 测试编号与状态 | - | - | - | - | 测试计划 T-254~T-286 全部 NOT TESTED | NOT TESTED |
| PD-06/11/12/13 | 未关闭 | - | - | - | OPEN_DECISIONS 保留 | **OPEN** |
| PD-14/15（R13 新增） | 04 引用 | - | - | - | OPEN_DECISIONS 登记 | **OPEN** |

### Round 13 矩阵结论

- 本轮修订项统一为 DESIGN_REVISED + NOT TESTED，**没有任何一项被宣布为真实数据库 PASS**；静态证据闭合项使用 DESIGN_PASS 并显式标注 NOT TESTED 的运行时部分。
- 唯一 OPEN 新增项：PD-14（同请求重复原事实明细）、PD-15（批次/流水 RLS 与 DEFINER 触发器边界）；PD-06/11/12/13 维持 OPEN。
- 本矩阵不替代修订报告；Git 基线、修改清单与未决问题以 `P0_B_DESIGN_REVIEW_REVISION_REPORT.md` Round 13 章节为准。

---

## Round 14 校准（基线 d421293；本轮修订，待负责人审查）

| 一致性项 | 04_DATABASE_DESIGN | 05_DATA_DICTIONARY | 06_RBAC | 08_COST | 14_BACKLOG | 状态 |
|---|---|---|---|---|---|---|
| Outbox 租约真实时钟语义（R14-B01） | §5.1.2 三类时间函数语义表；fn_set_outbox_updated_at 改 clock_timestamp()；四条 Worker SQL（领取/过期重领/失败/published/dead）WHERE 与 SET 全部改 clock_timestamp()；fn_check_outbox_status_update() 全部租约比较改 clock_timestamp()；并发保证表改写锁等待过期行为 | §3.14 字段口径不变 | - | - | R14-C01（P0-CORE-09） | DESIGN_REVISED + NOT TESTED |
| 锁等待期间租约过期（R14-B01 关键场景） | §5.1.2 WHERE 影响 0 行 + 触发器二次拦截双保险，覆盖"事务在租约到期前开始、等锁、到期后获锁"场景；published/失败/dead 三条终态路径均拒绝 | - | - | - | R14-C01 | DESIGN_REVISED + NOT TESTED |
| 调拨 RLS 递归消除（R14-I01） | §6.6.4 stock_transfers_delete 内联子查询替换为 SECURITY DEFINER 布尔函数 fn_transfer_has_completed_execution()（owner=cp_migration、SET search_path=public、REVOKE PUBLIC、仅 cp_app EXECUTE）；10 条 policy 递归复核表（#4 切断，#1-3/5-10 单向无环保留） | - | - | - | R14-C02（P0-CORE-08） | DESIGN_REVISED + NOT TESTED |
| 调拨明细状态化冻结（R14-I02） | §6.6.4 fn_check_stl_immutable 状态化重写：全状态冻结三列、status 单向迁移、executed 冻结库存事实五列、cancelled 整行冻结 | §7.5.2 字段冻结条目同步 | - | - | R14-C03（P3-MAT-07） | DESIGN_REVISED + NOT TESTED |
| 调拨表头冻结（R14-I02） | §6.6.4 新增 fn_check_transfer_header_freeze + trg_transfer_header_freeze：两端项目/仓库离开 draft 即冻结，approved 冻结两端，executed/cancelled 终态整行冻结；OR 项目范围不能借以改写第三项目 | §7.5.1 字段冻结条目同步 | - | - | R14-C04（P3-MAT-07） | DESIGN_REVISED + NOT TESTED |
| execution 状态机（R14-I02） | §6.6.5 fn_check_execution_status 按 TG_OP 分流：INSERT 强制 pending 起步（禁直插 completed/cancelled）+ 四关联列非空；UPDATE 分支四关联列不可变 + 终态整行冻结 | §7.5.3 字段不可变条目同步 | - | - | R14-C05（P3-MAT-07） | DESIGN_REVISED + NOT TESTED |
| request_line 不可变 + 一次性回填（R14-B05） | §6.5 fn_check_reversal_line_alignment UPDATE 分支重写：关键六列全状态不可变；reversal_fact_id 仅 NULL→非 NULL 一次回填，已非空后禁改禁清空；line 触发器去掉 WHEN 子句，非回填 UPDATE 不再绕过 | §5.5.1 不可变列条目同步 | - | §3.2 R14-B05 补充同步 | R14-C06（P2-COST-06） | DESIGN_REVISED + NOT TESTED |
| request_line 列级 GRANT（R14-B05） | §6.5 R14 列级授权块：REVOKE PUBLIC/cp_worker/cp_audit_ro；cp_app 仅 SELECT/INSERT + UPDATE(reversal_fact_id, status)；对象层与触发器、唯一约束三层职责表 | - | - | - | R14-C06 | DESIGN_REVISED + NOT TESTED |
| 幂等冲突 9 参数一致性（R14-B05） | §6.5 R14 比对表 + 步骤 E 增强读回 SQL；同键同参 200、同键异参 409 拒绝；并发唯一性归两条 UNIQUE，EXISTS 仅串行友好报错 | - | - | §3.2 同步 | R14-C07（P2-COST-06） | DESIGN_REVISED + NOT TESTED |
| 全量 FK 审计 | §6.5 **58 条**（R13 修正值，R14 未新增/未删除 FK） | §10 唯一键总表 | - | - | R14 复核 | DESIGN_PASS（静态）；真实 PG 约束 NOT TESTED |
| 测试编号与状态 | - | - | - | - | 测试计划 T-287~T-328 全部 NOT TESTED | NOT TESTED |
| PD-06/11/12/13/14/15 | 未关闭、未新增；R14-B05 与 R14-I01 修复均不依赖 PD-14/PD-15 结论 | - | - | - | OPEN_DECISIONS Round 14 补充 | **OPEN** |

### Round 14 矩阵结论

- 本轮 R14-B01/I01/I02/B05 四项缺陷修订项统一为 DESIGN_REVISED + NOT TESTED；**没有任何一项被宣布为真实数据库 PASS**，历史 Round 1~13 的 FIXED/PASS 不得作为 R14 验收结论。
- 58 条 FK 静态清单维持 R13 修正值不变；06_RBAC 为应用权限点矩阵，不含 stock_transfer/outbox/冲正表数据库角色内容，本轮无需同步。
- 未决决策：PD-06/11/12/13/14/15 全部继续 OPEN，本轮未关闭任何一项。
- 本矩阵不替代修订报告；Git 基线、修改清单、逐文件变更与未决问题以 `P0_B_DESIGN_REVIEW_REVISION_REPORT.md` Round 14 章节为准。

---

## Round 15 校准（基线 27a51b8；本轮修订，待负责人审查）

| 一致性项 | 04_DATABASE_DESIGN | 05_DATA_DICTIONARY | 06_RBAC | 08_COST | 14_BACKLOG | 状态 |
|---|---|---|---|---|---|---|
| 调拨表头第三项目越权（R15-I01） | §6.6.4 `stock_transfers_update` 明确 OR 仅证明参与方；§6.6.5 `fn_check_transfer_header_freeze` 端点变更要求 draft→draft、无 execution、OLD/NEW 双端项目范围、项目仓归属；新增 U1-U6 判定矩阵 | §7.5.1 更正 R14 错误结论并同步双端授权/PD-16 | §5.1 新增 `material:transfer:*`；§5.2/§6 单侧发起、审批/执行分离、端点双端范围 | - | R14-C04 更新；R15-C01 | DESIGN_REVISED + NOT TESTED |
| SECURITY DEFINER 探测通道（R15-I02） | §6.6.4 函数重写：调用者 tenant 一致 + 参与方/管理员校验 + 无权返回 TRUE；REVOKE cp_worker/cp_audit_ro/cp_admin；上下文/EXECUTE/BYPASSRLS/递归说明 | - | - | - | R14-C02 更新；R15-C02 | DESIGN_REVISED + NOT TESTED |
| 调拨明细/库存流水原子一致性（R15-I03） | §6.6.4 事务时序改写；`fn_check_stl_immutable` INSERT/状态迁移/终态冻结；`fn_check_move_project` pending 强制；T7 扩展；新增 `fn_check_stl_execution_consistency` + 延迟触发器 + `uq_ste_completed_per_line` | §7.5.2 更正 R14 错误结论并同步时序/双向闭合/PD-17 | - | - | R15-C03/C04/C05/C06 | DESIGN_REVISED + NOT TESTED |
| ActualCost 九参数幂等（R15-B05） | §6.5 完整绑定输入 SQL + 判定规则；更正 R14"SQL 已充分证明" | §5.5.1 同步状态机/九参数更正/PD-18 | - | §3.2 R15-B05 补充；§3.8 status 全集；§3.5 增加 line 回填步骤 | R15-C07 | DESIGN_REVISED + NOT TESTED |
| request_line 状态机（R15-B05） | §6.5 新增 `fn_check_reversal_line_status` + 状态矩阵 | §5.5.1 同步 | - | §3.2/§3.8 同步 | R14-C06 更新；R15-C08 | DESIGN_REVISED + NOT TESTED |
| 06 RBAC 同步 | - | - | 新增 transfer 权限点与角色引用；修正 R14"06 无需同步"结论 | - | - | DESIGN_REVISED |
| 测试编号与状态 | - | - | - | - | 测试计划 T-329 起全部 NOT TESTED | NOT TESTED |
| PD-06/11/12/13/14/15/16/17/18/19 | 未关闭 PD-06/11/12/13/14/15；新增 PD-16/17/18/19 保持 OPEN | - | - | - | OPEN_DECISIONS Round 15 补充 | **OPEN** |

### Round 15 矩阵结论

- R15-I01/I02/I03/B05 四项修订统一为 DESIGN_REVISED + NOT TESTED；**没有任何一项被宣布为真实数据库 PASS**；R14 报告中被独立审查证伪的四条结论（WITH CHECK 可阻止第三项目、DEFINER 不构成探测通道、pending→executed 已完整冻结、九参数已由 SQL 充分证明）已在 04/05/08 与本矩阵中显式更正。
- 58 条 FK 静态清单未新增/未删除，维持 R13 修正值；05 唯一键总表未新增被引用唯一键；新增的是部分唯一索引 `uq_ste_completed_per_line`（非 FK 目标）。
- 06_RBAC 本轮同步：新增 `material:transfer:*` 原子权限点与角色引用，并明确端点修改需双端范围；06 不再声称"无数据库/调拨内容"。
- 未决决策：PD-06/11/12/13/14/15 继续 OPEN；新增 PD-16（单侧编辑本端）、PD-17（表头 executed 推进时机）、PD-18（取消已回填 fact 的明细）、PD-19（跨项目单侧执行）均 OPEN，未替业务决策。
- 本矩阵不替代修订报告；Git 基线、修改清单与未执行测试以 `P0_B_DESIGN_REVIEW_REVISION_REPORT.md` Round 15 章节为准。

---

## Round 16 校准（基线 10b0a83；实质修订基线 d3f6482；本轮修订，待负责人审查）

| 一致性项 | 04_DATABASE_DESIGN | 05_DATA_DICTIONARY | 06_RBAC | 08_COST | 14_BACKLOG | 状态 |
|---|---|---|---|---|---|---|
| 上下文真实性 / GUC 伪造（R16-I01） | §5.2/§5.3 重写：`security.app_contexts` + `app_context_secrets` + `fn_context_open` + `fn_current_context` + 五个 helper；token 绑定 backend/xact/session_user/TTL；§5.3.4 注册清单；§5.2.4 权限边界 | §3.1 增加 R16-I01 说明：上下文来自 registry，不来自 app.* GUC | §6 增加“数据库权限边界（不得扩大）” | - | R16-C01/C02；R15-C02 更新 | DESIGN_REVISED + NOT TESTED |
| 四层双向闭合（R16-B01） | §6.5 扩展 `fn_check_reversal_line_alignment`；新增 `fn_check_reversal_closure` + 三个延迟约束触发器；事务时序/闭合事件表更新 | §5.5.1 增加双向闭合、pending+fact 禁止提交、终态规则 | - | §3.2/§3.6 增加 R16-B01 补充 | R16-C03/C05 | DESIGN_REVISED + NOT TESTED |
| 金额/数量一致性（R16-B02） | §6.5 fact INSERT/回填/状态迁移/COMMIT 四事件校验 ABS；line 正数 CHECK；已生成 fact 禁止改金额/数量 | §5.5.1 增加正数口径与四事件校验 | - | §3.1.1/§4 明确 line 真实列与 fact 负方向；§3.2 R16 补充 | R16-C04/C06 | DESIGN_REVISED + NOT TESTED |
| 16 项幂等读回（R16-B03） | §6.5 重写 SQL：join request/original，输出 `line_fact_pointer_eq`、`line_is_completed`、`is_idempotent_success` 等 16 项 | §5.5.1 同步 16 项成功条件 | - | §3.2 同步 | R16-C07 | DESIGN_REVISED + NOT TESTED |
| Round15 Git 证据更正 | - | - | - | - | - | 报告 Round 16 章节记录远程 main=10b0a83、R15 已 push；历史章节保留 |
| 测试编号与状态 | - | - | - | - | 测试计划 T-404~T-448 全部 NOT TESTED | NOT TESTED |
| HOLD-001 TTL-01 | §5.3.1/§5.3.2：`expires_at > statement_timestamp()`；失败关闭矩阵同步；STABLE 兼容性说明；绑定规则不变 | §3.1 上下文说明同步 | - | - | - | DESIGN_REVISED + NOT TESTED（T-410/T-449/T-450） |
| HOLD-001 AUDIT-01 | **AUDIT-D1 APPROVED：方案 A**；§5.1/§5.2.3/§5.2.4/§5.3.2/§5.3.3 同步为 `cp_audit_ro` 无 BYPASSRLS、仅 SELECT、RLS 限 tenant/project | - | §6 同步方案 A；应用层权限点不变 | - | - | **DESIGN_APPROVED + DESIGN_SYNCED；IMPLEMENTATION BLOCKED（AUDIT-D4）**；T-451 必测，T-452 未来条件测试；均 NOT TESTED |
| PD-06/11/12/13/14/15/16/17/18/19 | 全部保持 OPEN；本轮未关闭任何业务决策 | - | - | - | OPEN_DECISIONS Round 16 补充 | **OPEN** |

### Round 16 矩阵结论

- R16-I01/B01/B02/B03 四项修订统一为 DESIGN_REVISED + NOT TESTED；**没有任何一项被宣布为真实 PostgreSQL PASS**，静态 SQL 复核不冒充真实测试。
- R16-I01 不再接受“GUC 由后端设置”“只返回 boolean”“cp_app 内部账号”“仅凭据泄露才会伪造”等解释；信任锚改为“数据库凭据 + 仅服务端持有的引导密钥”。
- R16-B01/B02 的闭合由即时触发器 + COMMIT 延迟约束触发器共同保证；B03 的 16 项条件必须全部为真才允许幂等成功。
- 58 条 FK 静态清单未新增/未删除；R16 新增的是 CHECK 约束、函数与延迟约束触发器，不是循环外键。
- 未决决策：PD-06/11/12/13/14/15/16/17/18/19 全部 OPEN；本轮未替业务做决定。
- **HOLD-001**：TTL 语义已改为 `statement_timestamp()`（DESIGN_REVISED + NOT TESTED）；`cp_audit_ro` 已由负责人批准 **方案 A**（无 BYPASSRLS、RLS 限 tenant/project），04/06/R16 已同步；实施仍 BLOCKED（AUDIT-D4），T-451 必测、T-452 未来条件测试，均 NOT TESTED。
- **测试期望校正（2026-12-07）：** T-272 已由“BYPASSRLS 可读全部行”改为方案 A（同租户跨项目/跨租户 0 行、合法项目内可读、写 42501）；T-451 扩充为 A~E 五个子场景（跨租户、同租户跨项目、无上下文、写权限、合法读取），仍为一个主编号且 `NOT TESTED`。T-238/T-303/T-353/T-414 的只读拒绝预期不变。
- **测试总量（当前）：** T-001~T-452 共 **452 条**；已执行 **0**；`NOT TESTED` **452**；真实 PostgreSQL 16 测试 **0**；GitHub Actions **0 次运行（UNVERIFIED / NOT RUN）**。不得写成通过。
- 本矩阵不替代修订报告；Git 基线、修改清单、逐文件变更与未执行测试以 `P0_B_DESIGN_REVIEW_REVISION_REPORT.md` Round 16 章节为准。
