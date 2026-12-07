# P0-B 设计评审测试计划（Round 3）

> **本文件是测试计划，不是已执行测试的结果。** 所有测试将在 P0-B 实施阶段执行。
> 原则：核心隔离、资金与库存相关测试必须使用真实 PostgreSQL 16 与真实 Redis，禁止 Mock 代替。

## 1. 测试清单

### 1.1 租户/项目/RLS 隔离

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-01 | PostgreSQL 租户隔离 | 租户 A 无法 SELECT/INSERT/UPDATE/DELETE 租户 B 数据 |
| T-02 | 项目隔离 | 项目 A 无法访问项目 B 的 WBS/ActualCost/采购单 |
| T-03 | RLS 上下文隔离 | 事务级 set_config 互不污染 |
| T-04 | 连接池复用 | 归还连接后无残留上下文 |
| T-05 | 跨租户外键 | 插入跨租户引用被数据库拒绝 |
| T-06 | 跨项目外键 | 项目 A 引用项目 B WBS/任务被拒绝 |
| T-07 | RBAC 越权 | 12 类角色越权全部 403/404 |
| T-08 | 供应商数据范围 | 供应商只能访问自身单据；无法读 projects |
| T-09 | **RLS 策略组合（Round 3 新增）** | 方案 A 单策略下 tenant AND project 均生效；构造双 PERMISSIVE 对照验证 OR 失效被排除 |
| T-10 | **无上下文/空 scope 失败关闭（Round 3 新增）** | 缺 tenant_id、缺 project_scope、空 project_scope 均 0 行/写入被拒 |
| T-11 | **UPDATE 改 tenant_id/project_id 被拒（Round 3 新增）** | WITH CHECK + 触发器双防线 |
| T-12 | 普通账号无法绕过 RLS | cp_app 无 BYPASSRLS + FORCE RLS 生效 |

### 1.2 复合外键与唯一键

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-13 | 复合外键目标唯一键存在性 | 每个 FK 的目标唯一键存在（DDL 静态核验 + 空库建表成功） |
| T-14 | project_id=id 生成列 | projects.project_id 恒等于 id；wbs 引用成功 |
| T-15 | DocumentSequence 并发 | 高并发编号唯一 |

### 1.3 成本与冲正

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-16 | ActualCost normal 幂等 | 同一来源行重试/并发只生成一条 normal |
| T-17 | **冲正幂等（Round 3 新增）** | 同一 reversal_request_id 重复提交只生成一条 reversal |
| T-18 | **多次部分冲正（Round 3 新增）** | 多次部分冲正各自独立；累计不超原事实金额 |
| T-19 | **冲正并发（Round 3 新增）** | 两个并发冲正事务锁同一原事实行；超限者被拒；无死锁 |
| T-20 | **禁止冲正 reversal（Round 3 新增）** | 对 reversal 行再冲正被 CHECK/触发器拒绝 |
| T-21 | **同租户/项目/币种（Round 3 新增）** | reversal 与原事实三字段一致约束生效 |
| T-22 | 库存流水一致性 | 批次余额=流水合计，无负库存 |

### 1.4 月结与成员历史

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-23 | **月结竞争（Round 3 新增）** | 普通过账与关账同期间锁；closing 期间过账被拒；并发关账不产生双状态 |
| T-24 | 月结失败恢复 | closing→open 恢复，重跑幂等 |
| T-25 | **成员任职历史（Round 3 新增）** | 离项后重新入项生成新记录；同一时间仅一条有效任职 |
| T-26 | **离项撤销项目角色（Round 3 新增）** | left_at 置位后项目角色立即失效（触发器） |
| T-27 | 临时授权过期 | scope_end 到期后授权检查过滤 |

### 1.5 Round 4 新增测试

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-28 | **不可变事实 UPDATE/DELETE 拒绝（R4-B02）** | cp_app/cp_worker 对 actual_costs、stock_moves、audit_logs 执行 UPDATE/DELETE 被数据库拒绝；触发器拦截直连 SQL |
| T-29 | **不可变事实权限矩阵（R4-B02）** | cp_app 无 UPDATE/DELETE；cp_worker 对 outbox_events/business_event_logs 仅允许状态字段 UPDATE；cp_audit_ro 只读 |
| T-30 | **仓库项目归属（R4-I01）** | 公司仓批次必须显式指定项目；项目仓批次项目必须等于仓库项目；流水项目必须等于批次项目 |
| T-31 | **跨项目调拨（R4-I01）** | 仅 transfer 类型允许来源/目标批次项目不同；调拨不产生成本；需审批 |
| T-32 | **跨租户仓库引用拒绝（R4-I01）** | 插入租户 A 的批次引用租户 B 仓库被复合外键拒绝 |
| T-33 | **冲正跨行约束（R4-B05）** | reversal_of_id 指向不存在/不同租户/不同项目/不同币种/非 normal 事实均被拒绝 |
| T-34 | **冲正 reversal 拒绝（R4-B05）** | 对 reversal 行再冲正被触发器拒绝 |
| T-35 | **reversal_request_id 唯一（R4-B05）** | 同一 (tenant_id, reversal_request_id) 重复插入被部分唯一索引拒绝 |

### 1.6 Round 5 新增测试

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-36 | **不可变事实权限（R5-B01）** | cp_app UPDATE/DELETE actual_costs 被拒；cp_worker UPDATE/DELETE stock_moves 被拒；cp_audit_ro 业务写入失败 |
| T-37 | **有限状态更新表白名单（R5-B01）** | cp_worker 修改 business_event_logs 的 status/processed_at 成功；修改 event_id/payload/tenant_id/created_at 失败；outbox_events 同理 |
| T-38 | **权限-触发器组合（R5-B01）** | RLS、GRANT/REVOKE、触发器三者组合不能互相绕过（直连 SQL 也受限） |
| T-39 | **采购订单仓库归属（R5-I01）** | 项目 A 采购订单引用项目 B 项目仓被拒；引用公司仓允许 |
| T-40 | **领料单头表归属（R5-I01）** | 项目 A 领料单引用项目 B 项目仓被拒；引用公司仓允许 |
| T-41 | **领料行归属（R5-I01）** | 行批次≠领料单仓库、材料≠批次材料、批次项目≠领料单项目，均被拒 |
| T-42 | **调拨模型（R5-I01）** | 同租户跨项目调拨（审批）生成 transfer_out+transfer_in 两条配对流水；缺一整事务回滚；跨租户调拨被拒；并发调拨不重复库存；调拨不产生成本 |
| T-43 | **冲正字段方向（R5-B05）** | normal amount/qty ≥ 0；reversal ≤ 0（CHECK 拒绝违反） |
| T-44 | **冲正幂等参数一致性（R5-B05）** | 同一 reversal_request_id 携带不同金额/原事实 ID → 409 拒绝；一致 → 返回既有事实 |
| T-45 | **累计冲正含数量（R5-B05）** | 锁内 SUM(ABS(amount)) 与 SUM(ABS(qty)) 双上限校验 |

### 1.7 Round 6 新增测试

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-46 | **不可变事实权限逐表（R6-B01）** | cp_app/cp_worker 对 actual_costs、stock_moves、audit_logs 的 UPDATE/DELETE 均被拒（逐表验证，非抽样） |
| T-47 | **事件表状态白名单（R6-B01）** | outbox_events：cp_worker 仅可改 status/retry_count/available_at；business_event_logs：仅可改 status/error_message/processed_at；事实字段修改失败 |
| T-48 | **事件表状态转换（R6-B01）** | outbox pending→published/dead 允许；published→pending 拒绝；event_log pending→processed/failed 允许；非法转换拒绝 |
| T-49 | **调拨明细与配对流水（R6-I01）** | 一张调拨明细生成恰好 transfer_out+transfer_in 两行；缺一、数量不一致、跨调拨单关联均被拒 |
| T-50 | **调拨执行校验（R6-I01）** | 未审批执行被拒；来源批次/仓库/项目不匹配被拒；目标批次物料/仓库/项目不匹配被拒；目标批次自动创建成功且继承成本 |
| T-51 | **调拨并发与回滚（R6-I01）** | 并发调拨不超卖；多明细部分失败整笔回滚；调拨失败无孤立 Outbox 事件；已执行调拨禁改历史 |
| T-52 | **冲正幂等标识（R6-B05）** | 同一 reversal_request_id 推导同一 idempotency_key；normal 与 reversal 幂等键空间不重叠 |
| T-53 | **多原事实冲正锁顺序（R6-B05）** | 多原事实冲正按原事实 id 升序加锁；并发无死锁 |

### 1.8 Round 7 新增测试

| 编号 | 测试 | 关键断言 |
|---|---|---|
| T-54 | **不可变事实操作全面拒绝（R7-B01）** | cp_app/cp_worker 对 A 类表 UPDATE/DELETE/TRUNCATE 被拒；REFERENCES/TRIGGER 仅 cp_migration；cp_audit_ro 只读 |
| T-55 | **事件表主体字段与状态转换（R7-B01）** | outbox/business_event_logs 主体字段（id/tenant_id/aggregate_id/aggregate_type/event_type/payload/created_at/published_at）UPDATE 被拒；非法状态回退被拒；合法转换成功 |
| T-56 | **调拨执行记录配对（R7-I01）** | 执行记录 completed 时必须同时有 source_move_id/target_move_id；缺一被拒；流水 transfer_execution_id 与 transfer_line_key 唯一（恰好 out/in 两行） |
| T-57 | **调拨执行幂等（R7-I01）** | 同一 idempotency_key 重复提交返回既有执行记录，不重复扣减库存；目标批次不重复创建 |
| T-58 | **调拨 RLS 可见性（R7-I01）** | 来源/目标项目成员可见；无关项目成员不可见；公司管理员可见；跨租户拒绝 |
| T-59 | **调拨并发与 TOCTOU（R7-I01）** | 审批与执行并发、明细修改与执行并发、来源批次被其他业务扣减、目标批次并发创建、取消与执行竞争均按锁顺序安全 |
| T-60 | **多原事实冲正请求模型（R7-B05）** | 一次请求多行、请求级/行级幂等、同一 request_id 参数不一致 409、并发超额冲正拒绝、整体回滚无孤立 Outbox |

## 2. 测试分层

1. 单元层：权限判断、幂等键生成、冲正金额校验（纯函数）。
2. 集成层（真实 PG/Redis）：T-01~T-06、T-09~T-27。
3. API 层（真实服务）：T-07、T-08。
4. E2E：公司→项目→成员→角色→RLS→越权拒绝主链路。

## 3. 验收门禁

- T-01~T-12：P0-B 退出条件（RLS 隔离、越权拒绝）。
- T-16~T-21：P2 成本归集门禁。
- T-22、T-15：P3 库存与编号并发门禁。
- T-23~T-27：P2 月结与成员管理门禁。
- 以上任何一项以 Mock 通过，不计为验收证据。

### 1.9 Round 8 新增测试

**事件触发器（R8-B01）**

| 编号 | 测试 | 初始状态/角色 | 操作 | 预期 |
|---|---|---|---|---|
| T-61 | 修改 actual_costs | 已存在事实/cp_app | UPDATE | 拒绝（不可变触发器） |
| T-62 | 删除 actual_costs | 已存在事实/cp_app | DELETE | 拒绝 |
| T-63 | 修改 stock_moves | 已存在流水/cp_worker | UPDATE/DELETE | 拒绝 |
| T-64 | 修改 audit_logs | 已存在审计/cp_app | UPDATE | 拒绝 |
| T-65 | 修改 outbox_events.id | pending/cp_worker | 改 id | 拒绝（主体字段） |
| T-66 | 修改 outbox_events.tenant_id | pending/cp_worker | 改 tenant_id | 拒绝 |
| T-67 | 修改 outbox_events.payload | pending/cp_worker | 改 payload | 拒绝 |
| T-68 | 修改 outbox_events.aggregate_id | pending/cp_worker | 改 aggregate_id | 拒绝 |
| T-69 | outbox 非法状态回退 | published/cp_worker | 改回 pending | 拒绝 |
| T-70 | outbox 非法 retry_count | pending/cp_worker | 递减 retry_count | 拒绝 |
| T-71 | outbox 非法 published_at | - | 非 published 状态改时间 | 拒绝 |
| T-72 | outbox 合法转换 | pending/cp_worker | →published | 成功 |
| T-73 | event_log 主体字段修改 | pending/cp_worker | 改 event_id/consumer | 拒绝 |
| T-74 | event_log 非法状态转换 | processed/cp_worker | →pending | 拒绝（终态） |
| T-75 | event_log 合法重试 | failed/cp_worker | →retrying→processed | 成功 |
| T-76 | 并发 Worker 状态竞争 | 同一事件/两 Worker | 并发 UPDATE | 状态机与行锁保证唯一终态 |

**调拨事务模型（R8-I01，40 项场景 T-77~T-116）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-77 | 完整 out/in | 一明细恰好 out+in 两条，提交通过 |
| T-78 | 缺少 out | DEFERRABLE 触发器提交时拒绝 |
| T-79 | 缺少 in | 提交时拒绝 |
| T-80 | 两条 out | 唯一索引 (execution_id, transfer_line_key) 拒绝 |
| T-81 | 两条 in | 唯一索引拒绝 |
| T-82 | 数量不一致 | 配对触发器拒绝 |
| T-83 | 物料不一致 | fn_check_move_project 拒绝 |
| T-84 | 仓库不一致（out 批次非来源仓） | 拒绝 |
| T-85 | 仓库不一致（in 批次非目标仓） | 拒绝 |
| T-86 | 来源批次不一致 | 拒绝 |
| T-87 | 目标批次不一致 | 拒绝 |
| T-88 | 来源项目不一致 | 拒绝 |
| T-89 | 目标项目不一致 | 拒绝 |
| T-90 | tenant 不一致 | 复合外键/RLS 拒绝 |
| T-91 | 错误 transfer_id | 流水挂错调拨单被拒 |
| T-92 | 错误 transfer_line_id | 与执行记录不匹配被拒 |
| T-93 | 错误 execution_id | 执行记录不存在被拒 |
| T-94 | 重复执行同一调拨 | 幂等键返回既有执行，不重复扣减 |
| T-95 | 幂等重放 | 返回既有结果，无新流水 |
| T-96 | 并发超卖 | 来源批次行锁，后提交者余额不足回滚 |
| T-97 | 目标批次并发创建 | 批次唯一索引兜底，不重复创建 |
| T-98 | 审批与执行竞争 | 执行锁定调拨单校验 approved |
| T-99 | 取消与执行竞争 | 取消校验无 completed 执行 |
| T-100 | out 流水插入失败 | 整事务回滚，无单边库存变化 |
| T-101 | in 流水插入失败 | 整事务回滚 |
| T-102 | Outbox 原子性 | 事务失败无孤立事件 |
| T-103 | 跨项目 RLS-来源成员可见 | SELECT 命中 |
| T-104 | 跨项目 RLS-目标成员可见 | SELECT 命中 |
| T-105 | 无关项目成员不可见 | SELECT 0 行 |
| T-106 | 跨租户拒绝 | tenant_id 过滤 0 行 |
| T-107 | completed 后改配对流水 | 不可变触发器拒绝 |
| T-108 | completed 后删除流水 | 拒绝 |
| T-109 | 循环引用检查 | 执行记录无对 stock_moves 的 FK（静态检查） |
| T-110 | target_batch_id pending 为 NULL | 允许 |
| T-111 | target_batch_id executed 为 NULL | fn_check_transfer_line 拒绝 |
| T-112 | 目标批次物料不一致 | 拒绝 |
| T-113 | 目标批次租户不一致 | 拒绝 |
| T-114 | 目标批次项目不一致 | 拒绝 |
| T-115 | 多明细部分失败 | 整事务回滚 |
| T-116 | 多明细锁顺序 | 按来源批次 id 升序，无死锁 |

**ActualCost 多原冲正（R8-B05，15 项 T-117~T-131）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-117 | 单事实单次冲正 | 生成 1 条 reversal，请求 completed |
| T-118 | 多事实同一请求 | 每事实 1 条 reversal，明细行齐全 |
| T-119 | 同一原事实多次部分冲正 | 多次请求，累计不超余额 |
| T-120 | 请求级幂等 | 同 request_id 重放返回既有请求 |
| T-121 | 明细级幂等 | 同 (request_id,line_no) 不重复生成事实 |
| T-122 | 参数不一致 | 同 request_id 不同参数 → 409 |
| T-123 | 并发金额超额 | 锁内 SUM 校验，超限回滚 |
| T-124 | 并发数量超额 | 锁内 SUM(qty) 校验，超限回滚 |
| T-125 | 跨租户引用原事实 | 复合外键拒绝 |
| T-126 | 冲正 reversal 事实 | fn_check_reversal_target 拒绝 |
| T-127 | 修改原事实 | 不可变触发器拒绝 |
| T-128 | 删除原事实 | 拒绝 |
| T-129 | 明细关联事实不一致（项目/币种） | 触发器拒绝 |
| T-130 | 整体回滚 | 任一明细失败，请求与全部 reversal 回滚 |
| T-131 | Outbox 原子性 | reversal 事实与事件同事务，无孤立 |

> 以上 T-61~T-131 均为测试设计，真实 PostgreSQL 未执行，状态 **NOT TESTED**。

### 1.10 Round 9 新增测试

**事件重试状态机（R9-B01）**

| 编号 | 初始/角色 | 操作 | 预期 |
|---|---|---|---|
| T-132 | pending/cp_worker | retry_count+1、available_at 重排、status 保持 pending | 成功（合法重试） |
| T-133 | pending/cp_worker | retry_count 递减 | 拒绝 |
| T-134 | pending/cp_worker | 不递增 retry_count 但改 available_at | 拒绝（重试必须 +1） |
| T-135 | pending/cp_worker | 改 last_error | 成功 |
| T-136 | published/cp_worker | 改 last_error/retry_count | 拒绝（终态） |
| T-137 | pending/两 Worker 并发 | 条件 UPDATE 竞争 published | 仅一个成功，另一个影响 0 行幂等放弃 |
| T-138 | event_log failed | →retrying 且 retry_count+1 | 成功 |
| T-139 | event_log retrying | →retrying 但 retry_count 不增 | 拒绝 |
| T-140 | 已发布事件重放 | 重复投递 | 条件 UPDATE 影响 0 行，无重复终态 |

**调拨事务（R9-I01）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-141 | 流水引用 pending 执行记录（同事务） | fn_check_move_project 允许（不强制 completed） |
| T-142 | 流水引用 cancelled 执行记录 | 拒绝 |
| T-143 | execution 转 completed 但缺配对流水 | T7 约束触发器提交时拒绝 |
| T-144 | 仅 out 无 in 即提交 | 延迟约束触发器拒绝 |
| T-145 | 函数引用 execution_status/quantity 不存在字段 | 静态检查无残留（字段权威为 status、明细 quantity） |

**冲正 FK 闭环（R9-B05）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-146 | actual_costs.reversal_request_id 指向请求主表 | FK 成立，跨租户拒绝 |
| T-147 | 明细项目 ≠ 请求项目 | fn_check_reversal_request_project 拒绝 |
| T-148 | 原事实项目 ≠ 请求项目 | 拒绝 |
| T-149 | reversal_of_id 缺失的 reversal 行 | 行内 CHECK 拒绝 |
| T-150 | reversal_request_id 缺失的 reversal 行 | 触发器/FK 拒绝 |

> T-132~T-150 均为测试设计，真实 PostgreSQL 未执行，状态 **NOT TESTED**。

### 1.11 Round 10 新增测试

**调拨跨单据关联（R10-I01-A）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-151 | execution 引用其他调拨单的明细（transfer_id 不匹配） | 三列复合 FK 拒绝 |
| T-152 | 正确同调拨单引用 | 复合 FK 通过 |

**调拨 RLS（R10-I01-B）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-153 | 来源项目成员 SELECT transfers/lines/executions | 可见 |
| T-154 | 目标项目成员 SELECT | 可见 |
| T-155 | 无关项目成员 SELECT | 0 行 |
| T-156 | 公司管理员 SELECT | 可见 |
| T-157 | 跨租户用户 SELECT | 0 行 |
| T-158 | 缺失 tenant 上下文 | 失败关闭（0 行/写入拒绝） |
| T-159 | 空 project_scope 非管理员 | 调拨记录 0 行 |
| T-160 | lines/executions INSERT 无对应 transfer | 子查询 WITH CHECK 拒绝 |
| T-161 | executions UPDATE/DELETE | 无策略默认拒绝 |

**pending 生命周期（R10-I01-C，模型 B）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-162 | INSERT pending 后无流水即提交 | T7 延迟触发器拒绝 |
| T-163 | 仅一条流水提交 | pair/T7 拒绝 |
| T-164 | 两条流水但未转 completed | T7 拒绝 |
| T-165 | completed 但缺配对 | T7 拒绝 |
| T-166 | cancelled execution 写流水 | fn_check_move_project 拒绝 |
| T-167 | 执行/取消竞争 | 调拨单行锁，后到者按状态拒绝 |
| T-168 | 审批/执行竞争 | 执行事务校验 approved，未审批拒绝 |

**Outbox 领取（R10-B01）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-169 | 两 Worker 同时领取同一事件 | SKIP LOCKED + 条件 UPDATE，仅一个成功 |
| T-170 | Worker 崩溃，lease 超时 | 事件可被其他 Worker 重新领取 |
| T-171 | 旧 Worker 恢复后写入 | claim 失效，影响 0 行 |
| T-172 | 已发布事件重放 | 领取查询排除 published，无重复副作用 |

**冲正 FK 与项目一致性（R10-B05）**

| 编号 | 场景 | 预期 |
|---|---|---|
| T-173 | reversal 事实项目 ≠ 请求项目 | fn_check_reversal_fact_project 拒绝 |
| T-174 | 原事实项目 ≠ 请求项目 | 拒绝 |
| T-175 | request_lines.project_id 跨项目 | 复合 FK/触发器拒绝 |
| T-176 | reversal_of_id / reversal_request_id FK | 跨租户引用被拒 |
| T-177 | 并发冲正同一原事实 | 行锁 + 累计上限，超额回滚 |
| T-178 | 冲正整体回滚 Outbox 原子性 | 失败无孤立事件 |

> T-151~T-178 均为测试设计，真实 PostgreSQL 未执行，状态 **NOT TESTED**。

---

### Round 11 新增测试（T-179 ~ T-222）

#### Outbox 领取协议与触发器（T-179 ~ T-187）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-179 | Worker 正常领取事件（claim_token 变化，retry_count 不变） | 触发器放行，领取 SQL 影响 1 行，retry_count 保持原值 | **真实 DB + 触发器** |
| T-180 | Worker 投递失败重试（retry_count 原子 +1，claim 清空） | 触发器放行，retry_count 精确 +1，claim_token/lease_until 置 NULL | 真实 DB + 触发器 |
| T-181 | Worker 领取时强制修改 retry_count | 触发器拒绝（claim 变化 + retry_count 变化不匹配领取/重试模式） | 真实 DB + 触发器 |
| T-182 | 两 Worker 并发 FOR UPDATE SKIP LOCKED 领取同一事件 | 仅一个影响 1 行，另一个影响 0 行；成功领取者 claim_token 唯一 | 并发 + 真实 DB |
| T-183 | Worker A 领取后 lease 过期，Worker B 重领 | Worker B 领取成功（claim_token 被覆盖，retry_count 不变） | 真实 DB + 时间推进 |
| T-184 | 旧 Worker（lease 过期后）尝试投递成功 | SQL `lease_until > now()` 不匹配，影响 0 行 | 真实 DB + 时间推进 |
| T-185 | 旧 Worker（lease 过期后）尝试投递失败 | SQL `lease_until > now()` 不匹配，影响 0 行；retry_count 不被非法 Worker 递增 | 真实 DB + 时间推进 |
| T-186 | Worker A 领取后 Worker B 重领，Worker A 再尝试投递 | `claim_token` 不匹配（已被 B 覆盖），影响 0 行 | 并发 + 真实 DB |
| T-187 | 已 published 事件被 Worker 再次 UPDATE 任何字段 | 触发器拒绝（终态禁止任何 UPDATE） | 真实 DB + 触发器 |
| T-188 | claim_token 不匹配时 Worker 尝试投递（从未领过的 Worker） | `claim_token = :my_token` 不匹配，影响 0 行 | 真实 DB |

#### 调拨 RLS（T-189 ~ T-202）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-189 | 来源项目成员 INSERT 调拨单（source_project_id 在 scope） | RLS WITH CHECK 放行 | RLS + 真实 DB |
| T-190 | 目标项目成员 INSERT 调拨单（target_project_id 在 scope） | RLS WITH CHECK 放行 | RLS + 真实 DB |
| T-191 | 同租户无关项目成员 INSERT 调拨单（source/target 均不在 scope） | RLS WITH CHECK 拒绝 | RLS + 真实 DB |
| T-192 | 公司管理员 INSERT 调拨单（跨任意项目） | RLS WITH CHECK 放行 | RLS + 真实 DB |
| T-193 | 跨租户成员读写调拨单 | RLS USING/WITH CHECK tenant_id 条件拒绝 | RLS + 真实 DB |
| T-194 | transfers UPDATE 时修改 source_project_id 为 scope 外值 | WITH CHECK 拒绝（新记录的 source 不在范围） | RLS + 真实 DB |
| T-195 | transfers UPDATE 时修改 target_project_id 为 scope 外值 | WITH CHECK 拒绝 | RLS + 真实 DB |
| T-196 | transfers DELETE 已存在 completed 执行记录的 draft | 子查询 EXISTS 拒绝 | RLS + 真实 DB |
| T-197 | stock_transfer_lines UPDATE 修改 transfer_id 指向无关调拨单 | WITH CHECK + `transfer_id = OLD.transfer_id` 拒绝 | RLS + 真实 DB |
| T-198 | executions INSERT 但 transfer 不在项目范围 | RLS WITH CHECK 拒绝 | RLS + 真实 DB |
| T-199 | 无 cp_app 权限的普通角色直接 UPDATE execution pending→completed | 权限拒绝（cp_app 才有 executions 的 UPDATE） | 权限 |
| T-200 | cp_app UPDATE execution pending→completed（项目范围校验） | RLS USING/WITH CHECK 放行，触发器校验终态合法性 | RLS + 真实 DB + 触发器 |
| T-201 | cp_app UPDATE execution completed→pending | fn_check_execution_status 拒绝（终态不可回退） | 真实 DB + 触发器 |
| T-202 | tenant_id GUC 未设置时 SELECT transfers | `fn_current_tenant_id()` 返回 NULL，RLS USING `tenant_id = NULL`（FALSE）→ 全拒绝 | RLS + 真实 DB |
| T-203 | GUC 篡改威胁模型（攻击者 cp_app + SET app.tenant_id=X） | 连接层防护（pg_hba.conf + 连接池清理），威胁已在 §6.6.4 声明 | 安全审计 |

#### T7 延迟触发器（R11-I02 修复验证）（T-204 ~ T-214）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-204 | INSERT execution(pending) → 插两条流水(out/in) → UPDATE completed → COMMIT | **R11 修复后：成功！** 延迟触发器查询到 completed + 两条流水 → 放行 | DEFERRABLE + 真实 DB + 触发器 |
| T-205 | INSERT execution(pending) → COMMIT（无 UPDATE completed） | 触发器查询到当前仍为 pending → 拒绝提交 | DEFERRABLE + 真实 DB |
| T-206 | INSERT execution(pending) → 插两条流水(out+in) → UPDATE cancelled → COMMIT | **R12-I02 修正**: cancelled 有流水(out_cnt=1, in_cnt=1) → 拒绝提交(业务不变量:取消执行不得留下库存事实) | DEFERRABLE + 真实 DB |
| T-207 | INSERT execution(pending) → 插一条 out 流水 → UPDATE cancelled → COMMIT | **R12-I02 修正**: cancelled 有流水(out_cnt=1) → 拒绝提交 | DEFERRABLE + 真实 DB |
| T-208 | INSERT execution(pending) → 插一条 out 流水 → UPDATE completed → COMMIT | completed 只有 out 没有 in → 拒绝提交 | DEFERRABLE + 真实 DB |
| T-209 | INSERT execution(pending) → 插一条 in 流水 → UPDATE completed → COMMIT | completed 只有 in 没有 out → 拒绝提交 | DEFERRABLE + 真实 DB |
| T-210 | INSERT execution(pending) → 插两条流水(out qty=100, in qty=90) → UPDATE completed → COMMIT | out_qty ≠ in_qty → 拒绝提交 | DEFERRABLE + 真实 DB |
| T-211 | 同事务内 INSERT pending → UPDATE pending(改 available_at) → UPDATE completed → COMMIT | 多次 UPDATE 后延迟触发器查当前状态=completed → 放行（按最终状态判断） | DEFERRABLE + 真实 DB |
| T-212 | 执行事务内 UPDATE completed 时一条流水 FAIL → 事务 ROLLBACK | 回滚后无孤立流水、execution 不存在 | 真实 DB + 事务 |
| T-213 | 并发两事务各 INSERT execution 同 transfer_line 不同 id → 各自 UPDATE completed | 互不干扰，各自触发 T7 校验独立 | 并发 + DEFERRABLE |
| T-214 | 执行事务内 UPDATE execution status=pending(其他字段变) → COMMIT | 触发器查询到 pending → 拒绝（孤立 pending） | DEFERRABLE + 真实 DB |

#### ActualCost 冲正四层关系闭合（R11-B05 验证）（T-215 ~ T-222）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-215 | request.project_id ≠ line.project_id | FK + 触发器拒绝（fn_check_reversal_fact_project） | 真实 DB + 触发器 |
| T-216 | line.project_id ≠ original_fact.project_id | 触发器拒绝 | 真实 DB + 触发器 |
| T-217 | reversal_fact.project_id ≠ request.project_id | 触发器拒绝 | 真实 DB + 触发器 |
| T-218 | reversal_fact.reversal_of_id 指向 original_fact A，但 line 引用的是 original_fact B | **R11 新增触发器** fn_check_reversal_line_alignment 拒绝 | 真实 DB + 触发器 |
| T-219 | line.reversal_fact_id 指向 reversal_fact X，但 X 的 reversal_request_id 不匹配该 line.request_id | fn_check_reversal_line_alignment 拒绝 | 真实 DB + 触发器 |
| T-220 | 跨租户 FK 引用（reversal_fact 引用其他租户的 original_fact） | `(tenant_id, reversal_of_id)` 自引用 FK 拒绝 | 真实 DB + FK |
| T-221 | 对 reversal 类型的 fact 再创建 reversal_fact（reversal_of_id 指向 reversal） | fn_check_reversal_target 拒绝 | 真实 DB + 触发器 |
| T-222 | 建表缺失 reversal_of_id 自引用 FK（人为从 schema 中删掉该 FK） | 静态审计/建表脚本检查失败（§6.5 要求）；若不删 FK 则测试通过 | 静态审计 |

---

### Round 12 新增测试（T-223 ~ T-250）

#### Outbox 终态字段与领取完整性（R12-B01）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-223 | 正常领取后触发器放行（claim 变 + retry 不变 + lease 非 NULL） | 触发器识别为合法领取，放行 | 真实 DB + 触发器 |
| T-224 | 领取时 claim_token 设为 NULL | 触发器拒绝（领取必须有非 NULL claim） | 真实 DB + 触发器 |
| T-225 | 领取时 lease_until 设为 NULL | 触发器拒绝（领取必须同时设置 lease_until） | 真实 DB + 触发器 |
| T-226 | 领取时同时修改 last_error | 触发器拒绝（领取不得修改 last_error） | 真实 DB + 触发器 |
| T-227 | 领取时同时修改 retry_count（claim 变 + retry 变） | 触发器拒绝（既不是领取也不是失败重试） | 真实 DB + 触发器 |
| T-228 | 投递成功时 available_at 清空（SET available_at=NULL） | 触发器放行（终态允许 available_at 设 NULL） | 真实 DB + 触发器 |
| T-229 | 投递成功时 available_at 设非 NULL | 触发器拒绝（终态必须清空 available_at） | 真实 DB + 触发器 |
| T-230 | 投递成功时 claim_token 未清空 | 触发器拒绝（终态必须清空 claim_token） | 真实 DB + 触发器 |
| T-231 | 正常转 dead（claim 清空 + lease 清空 + available_at 清空） | 触发器放行 | 真实 DB + 触发器 |
| T-232 | 转 dead 时 claim_token 非 NULL | 触发器拒绝 | 真实 DB + 触发器 |
| T-233 | 已 published 事件被 Worker UPDATE 任何字段 | 触发器拒绝（终态禁止任何更新） | 真实 DB + 触发器 |
| T-234 | 已 dead 事件被 UPDATE 任何字段 | 触发器拒绝 | 真实 DB + 触发器 |

#### transfer_id 不可变（R12-I01）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-235 | UPDATE stock_transfer_lines SET transfer_id = 其他调拨单 | **R12-I01**: fn_check_stl_immutable BEFORE UPDATE 触发器拒绝 | 真实 DB + 触发器 |
| T-236 | UPDATE stock_transfer_lines SET tenant_id = 其他租户 | fn_check_stl_immutable 触发器拒绝 | 真实 DB + 触发器 |
| T-237 | cp_worker 尝试 UPDATE stock_transfer_executions | REVOKE ALL FROM cp_worker → 无 UPDATE 权限 | 权限 |
| T-238 | cp_audit_ro 尝试 UPDATE stock_transfer_executions | REVOKE ALL FROM cp_audit_ro → 无 UPDATE 权限 | 权限 |
| T-239 | 普通 cp_app 在项目范围外 UPDATE execution | RLS USING/WITH CHECK 拒绝 | RLS + 真实 DB |
| T-240 | cp_app 合法 UPDATE execution pending→completed（项目范围已验证） | ste_update policy TO cp_app 放行 + fn_check_execution_status 放行 | RLS + 真实 DB + 触发器 |
| T-241 | stock_transfer_executions UPDATE policy 未指定 TO cp_app 时的默认行为 | **R12 修复前伪问题**: 原 policy 适用于 PUBLIC，cp_worker 也能执行；修复后 TO cp_app 正确限制 | 安全审计 |

#### T7 cancelled 零流水（R12-I02 验证补充）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-242 | INSERT execution(pending) → 零流水 → UPDATE cancelled → COMMIT | cancelled + 零流水 → 放行 | DEFERRABLE + 真实 DB |
| T-243 | INSERT execution(pending) → 一条 out → UPDATE cancelled → COMMIT | cancelled + out_cnt=1 → 拒绝 | DEFERRABLE + 真实 DB |
| T-244 | INSERT execution(pending) → 一条 in → UPDATE cancelled → COMMIT | cancelled + in_cnt=1 → 拒绝 | DEFERRABLE + 真实 DB |
| T-245 | INSERT execution(pending) → out+in → UPDATE cancelled → COMMIT | cancelled + out_cnt=1, in_cnt=1 → 拒绝 | DEFERRABLE + 真实 DB |

#### ActualCost 孤立 reversal_fact + 变量名修复验证（R12-B05）

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-246 | INSERT reversal_fact 但找不到匹配的 request_line（孤立 reversal_fact） | **R12-B05**: fn_check_reversal_line_alignment INSERT 分支 NOT FOUND → 拒绝（Round 11 这里错误地允许继续） | 真实 DB + 触发器 |
| T-247 | fn_check_reversal_line_alignment UPDATE 分支中 v_line_original_fact_id（未声明变量）被引用 | **R12-B05 已修复**: 变量名修正为 v_fact_original_fact，不再有运行时 "column does not exist" 错误 | PL/pgSQL 静态验证 |
| T-248 | 同一 request_line 被两次 INSERT reversal_fact（重复冲正） | INSERT 分支 EXISTS 检查拒绝 | 真实 DB + 触发器 |
| T-249 | UPDATE line 回填 reversal_fact_id，但 fact 的 reversal_request_id 与 line.request_id 不匹配 | UPDATE 分支拒绝（双向引用必须精确对齐） | 真实 DB + 触发器 |
| T-250 | UPDATE line 回填 reversal_fact_id，但 fact 不存在或跨租户 | UPDATE 分支拒绝（找不到 fact） | 真实 DB + 触发器 |

#### FK 全量审计

| 编号 | 场景 | 预期结果 | 层级 |
|---|---|---|---|
| T-251 | §6.5 FK 逐条核对：源字段存在、目标字段存在、目标唯一键列序匹配 | **R13 校准：实际 58 条**（旧写 57 为计数错误）；静态 DESIGN_PASS 58 / UNKNOWN 0；真实库未执行 | 静态审计 |
| T-252 | reversal_of_id 自引用 FK：源 actual_costs 表存在 reversal_of_id 列 | 字段存在 + 引用 actual_costs(tenant_id,id) UNIQUE 键（R13 U-01：该键须实施期显式创建） | 静态审计 + 真实 DB FK |
| T-253 | reversal_request_lines 三条 FK(request_id, original_fact_id, reversal_fact_id) 全部有唯一键支持 | 静态证据闭合（DESIGN_PASS），非真实数据库 PASS；真实约束创建 NOT TESTED | 静态审计 |

---

### Round 13 新增测试（T-254 ~ T-284）

> 全部为设计层测试计划，执行状态统一 **NOT TESTED**；"需要真实 PG"=是表示该用例只能在真实 PostgreSQL 16 + 角色/RLS/触发器环境执行，本轮未执行。
> 通用初始数据（除特别说明）：租户 T1；项目 P1（来源）、P2（目标）；用户 U1 仅 P1 成员、U2 仅 P2 成员、U3 双项目成员、U4 同租户但两项目均非成员；outbox 事件 E1(pending)；调拨单 TR1(P1→P2) + 行 L1 + 执行记录 EX1。

#### R13-B01 Outbox 列级授权、租约与终态保护

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-254 | R13-B01 | E1 pending | cp_worker | 领取 SQL（UPDATE 6 列，无 updated_at）WHERE status='pending' | 成功；updated_at 由 trg_outbox_set_updated_at 自动刷新；无权限错误 | 权限+触发器 | 是 | NOT TESTED |
| T-255 | R13-B01 | E1 已被 U-worker 领取（claim=C1，lease 未来） | cp_worker | 失败 SQL：SET status='pending',retry_count=retry_count+1,claim=NULL,lease=NULL,last_error=...,available_at=... WHERE claim=C1 AND lease>now() | 成功；retry_count 恰增 1；claim/lease 释放；updated_at 自动刷新 | 权限+触发器 | 是 | NOT TESTED |
| T-256 | R13-B01 | E1 已领取 lease 未来 | cp_worker | published SQL：status='published',claim=NULL,lease=NULL,available_at=NULL,last_error=NULL | 成功；终态行 retry_count 不变 | 权限+触发器 | 是 | NOT TESTED |
| T-257 | R13-B01 | E1 retry_count 达上限且已领取 | cp_worker | dead SQL：status='dead' + claim/lease/available_at 清空 | 成功；retry_count 不变 | 权限+触发器 | 是 | NOT TESTED |
| T-258 | R13-B01 | E1 pending | cp_worker | 直接 `UPDATE outbox_events SET updated_at='2000-01-01' WHERE id=E1` | 权限错误（updated_at 不在 6 列 GRANT）；触发器路径外不可手写时间 | 权限 | 是 | NOT TESTED |
| T-259 | R13-B01 | E1 pending | cp_worker | 领取时 lease_until = now()+interval '5 minute'（未来） | 触发器放行；retry_count 不变；last_error/available_at/主体字段未变 | 触发器 | 是 | NOT TESTED |
| T-260 | R13-B01 | E1 pending | cp_worker | 领取时 lease_until = now()-interval '1 minute'（过去） | 触发器拒绝（NEW.lease_until <= now()） | 触发器 | 是 | NOT TESTED |
| T-261 | R13-B01 | E1 旧 claim=C0 且 lease 已过期 | cp_worker（新实例） | 重领：claim=C1, lease=未来 WHERE status='pending' | 触发器识别过期重领并放行；claim_token 被替换；retry_count 不变 | 触发器 | 是 | NOT TESTED |
| T-262 | R13-B01 | E1 claim=C0 lease 未过期 | cp_worker（另一实例） | 尝试抢占：claim=C1, lease=未来（不带旧 token 条件的直接 UPDATE） | 触发器拒绝（OLD.lease_until 未过期，禁止抢占） | 触发器 | 是 | NOT TESTED |
| T-263 | R13-B01 | E1 已被领取 lease 未来 | 旧 Worker（持 C1，等待至 lease 过期后） | 用 C1 执行失败 SQL（WHERE lease>now() 不命中） | 0 行更新；若绕过 WHERE 直接 UPDATE，触发器以 OLD.lease_until<=now() 拒绝 | 触发器+SQL | 是 | NOT TESTED |
| T-264 | R13-B01 | E1 pending（OLD.claim_token IS NULL） | cp_worker | 直接构造终态 UPDATE（status='published'）跳过领取 | 触发器拒绝（OLD.claim_token IS NULL，终态必须来自有效 claim） | 触发器 | 是 | NOT TESTED |
| T-265 | R13-B01 | E1 已领取但 OLD.lease_until IS NULL（异常构造） | cp_worker | 终态 UPDATE | 触发器拒绝（OLD.lease_until IS NULL） | 触发器 | 是 | NOT TESTED |
| T-266 | R13-B01 | E1 status='published' | cp_worker | 对终态行任意 UPDATE（含只改 last_error） | 触发器拒绝（终态后禁止任何 UPDATE）；dead 同理 | 触发器 | 是 | NOT TESTED |
| T-267 | R13-B01 | E1 pending | cp_worker | 绕过应用 SQL 的 WHERE，直接 `UPDATE ... SET claim_token=:x, lease_until=:y` 构造已过期租约 | T-260 规则拒绝；再尝试 claim 非空但 lease NULL | 拒绝（领取必须双字段且未来） | 触发器 | 是 | NOT TESTED |

#### R13-I01 调拨三表角色矩阵与 RLS 可见性

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-268 | R13-I01 | TR1/L1/EX1 | cp_app（设租户+P1 上下文） | 三表 SELECT/INSERT/UPDATE 全命令 | 按 policy 放行（UPDATE execution 仅 pending 行） | DAC+RLS | 是 | NOT TESTED |
| T-269 | R13-I01 | TR1 draft/cancelled 无 completed execution | cp_app | DELETE stock_transfers；DELETE lines/executions | transfers：policy+GRANT 双层通过时可删；lines/executions：无 DELETE GRANT，权限拒绝 | DAC+RLS | 是 | NOT TESTED |
| T-270 | R13-I01 | 任意 | PUBLIC（未授权角色） | 三表各四命令 | 全部权限错误（REVOKE ALL FROM PUBLIC 生效） | DAC | 是 | NOT TESTED |
| T-271 | R13-I01 | 任意 | cp_worker | 三表 SELECT/INSERT/UPDATE/DELETE | 全部拒绝（REVOKE ALL FROM cp_worker；且 policy TO 不含 cp_worker） | DAC+RLS | 是 | NOT TESTED |
| T-272 | R13-I01 / HOLD-001 | 任意 | cp_audit_ro | INSERT/UPDATE/DELETE 三表；以租户 A/项目 P1 上下文 SELECT 同租户 P2、其他租户、P1 | 写：全部 42501；同租户跨项目 0 行；跨租户 0 行；P1 合法 SELECT 成功；审计只读不得绕过项目 RLS | DAC+RLS | 是 | NOT TESTED |
| T-273 | R13-I01 | TR1 | cp_app（不设 app.tenant_id GUC） | 三表任意写 | fn_current_tenant_id 取 NULL → 所有 USING/WITH CHECK 失败（fail-closed） | RLS | 是 | NOT TESTED |
| T-274 | R13-I01 | TR1 | cp_app（有租户、无 app.project_ids） | 三表任意写 | 项目 scope 为空 → 拒绝（fail-closed） | RLS | 是 | NOT TESTED |
| T-275 | R13-I01 | TR1 P1→P2 | cp_app + U1（仅 P1 成员） | 执行调拨全事务（execution + out/in moves） | OR 策略单侧命中：三调拨表可见可写；批次/流水表当前无 RLS，触发器读目标批次成功 | RLS+触发器 | 是 | NOT TESTED |
| T-276 | R13-I01 | 同上 | cp_app + U2（仅 P2 成员） | 同 T-275 | 成功（另一侧 OR 命中） | RLS+触发器 | 是 | NOT TESTED |
| T-277 | R13-I01 | 同上 | cp_app + U3（双项目成员） | 同 T-275 | 成功（两侧命中） | RLS+触发器 | 是 | NOT TESTED |
| T-278 | R13-I01 | 同上 | cp_app + U4（两项目均非成员） | INSERT execution | WITH CHECK 不命中 → 拒绝，事务首条写入即失败 | RLS | 是 | NOT TESTED |
| T-279 | R13-I01 | TR1 执行中 | cp_app + U1 | 观察 SECURITY INVOKER 触发器内对 stock_batches/stock_moves 的查询 | 当前两表无 RLS：查询不被过滤，跨项目实体可读（与 04 R13 分析一致）；若 PD-15 启用 RLS 而触发器未改 DEFINER，则目标批次/对向流水 NOT FOUND → 合法调拨误拒（预案验证用例） | 触发器+RLS | 是 | NOT TESTED |
| T-280 | R13-I01 | 角色成员关系审计 | 安全审计 | 检查 pg_auth_members 不存在 cp_app→cp_worker 等成员继承 | 无继承行；若存在则矩阵失效（实施验收项） | 安全审计 | 是 | NOT TESTED |

#### R13-B05 ActualCost 四层闭合与并发

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-281 | R13-B05 | request RQ1 + line LN1(idempotency_key=K1) + 原事实 F1 | cp_app | INSERT reversal fact，idempotency_key=K1 | 触发器按 K1 定位唯一 line，请求/原事实/line_no 断言全过，插入成功 | 触发器 | 是 | NOT TESTED |
| T-282 | R13-B05 | PD-14 场景：RQ1 下 LN1、LN2 均引用 F1（键 K1/K2 不同） | cp_app | 依次 INSERT 两条 reversal fact（K1、K2） | 不抛 too_many_rows（R12 旧写法会抛）；各行按各自键精确定位；业务是否允许该数据本身仍属 PD-14 OPEN | 触发器 | 是 | NOT TESTED |
| T-283 | R13-B05 | LN1 键 K1 | cp_app | INSERT fact 键 K1 但 reversal_of_id 与 LN1.original_fact_id 不同 | 触发器拒绝（reversal_of_id 对齐断言） | 触发器 | 是 | NOT TESTED |
| T-284 | R13-B05 | 两个并发事务同键 K1 | cp_app ×2 会话 | 会话 A/B 同事务：FOR UPDATE 锁 F1 → INSERT line/fact；后到者 ON CONFLICT DO NOTHING 后幂等读回 | 一者提交一者走幂等读路径；无重复行；无死锁（id 升序锁） | 并发 | 是 | NOT TESTED |
| T-285 | R13-B05 | LN1 回填 reversal_fact_id 指向 fact FX，但 FX.idempotency_key≠K1 | cp_app | UPDATE line SET reversal_fact_id=FX | UPDATE 分支键同值断言拒绝 | 触发器 | 是 | NOT TESTED |
| T-286 | R13 U-01 | 迁移脚本在仅含 PK(id) 的 actual_costs 上建复合 FK | cp_migration | 直接 CREATE FK reversal_of_id→actual_costs(tenant_id,id) | DDL 失败（无匹配 UNIQUE/PK）；先建 UNIQUE(tenant_id,id) 后成功（R13-C05 验收） | 迁移 | 是 | NOT TESTED |

> T-179~T-286 全部为 **设计层测试计划**，真实 PostgreSQL/RLS/触发器/并发 **未执行**，状态均为 **NOT TESTED**。
> 全部测试执行后才能进入 P0-B Design Gate 验收；设计层修复完成 ≠ 功能层已验证。
> Round 13 编号区间 T-254~T-286，与历史编号无重复（前序最大 T-253）。

### Round 14 测试（R14-B01 / R14-I01 / R14-I02 / R14-B05），编号 T-287 起

> 通用初始数据：租户 T1、T2；项目 P1（来源）、P2（目标）、P3（第三方项目）；U1 仅 P1、U2 仅 P2、U3 双成员、U4 两项目均非成员、U5 公司管理员、U6 属于 T2；outbox E1；调拨 TR1(P1→P2)+行 L1+执行 EX1；冲正请求 RQ1+明细 LN1(键 K1)+原事实 F1。所有用例真实 PG=是，状态均 **NOT TESTED**。

#### R14-B01 Outbox 真实时钟语义（clock_timestamp）

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-287 | R14-B01 | E1 pending | cp_worker | 审查四条 Worker SQL 与触发器文本，grep 租约路径无 now()/transaction_timestamp() | 仅 created_at 默认值保留 now()；全部租约/available_at 比较为 clock_timestamp() | 静态 | 是 | NOT TESTED |
| T-288 | R14-B01 | E1 被 W1 领取（lease=clock+30s） | cp_worker W1/W2 两会话 | W2 持有 E1 行锁；W1 事务先 BEGIN 后阻塞等待，待 lease 过期后 W2 提交，W1 再执行失败 SQL | W1 获得锁时 clock_timestamp() 已推进，WHERE lease>clock_timestamp() 不命中→0 行；触发器路径同样拒绝 | 并发 | 是 | NOT TESTED |
| T-289 | R14-B01 | 同 T-288 时序 | cp_worker W1 | W1 在锁等待过期后执行 published SQL | 0 行更新；绕过 WHERE 直连 UPDATE 时触发器以 OLD.lease_until<=clock_timestamp() 拒绝 | 并发+触发器 | 是 | NOT TESTED |
| T-290 | R14-B01 | 同 T-288 时序 | cp_worker W1 | W1 在锁等待过期后执行 dead SQL | 同 T-289，拒绝；dead 终态不得由过期 Worker 写入 | 并发+触发器 | 是 | NOT TESTED |
| T-291 | R14-B01 | E1 旧 lease 已真实过期 | cp_worker 新实例 | 重领 SQL（WHERE lease<clock_timestamp()）SET lease=clock_timestamp()+30s | 成功；触发器过期重领分支 OLD.lease_until<clock_timestamp() 放行，claim_token 替换 | 触发器+SQL | 是 | NOT TESTED |
| T-292 | R14-B01 | E1 领取中 | cp_worker | 领取 SET lease_until=clock_timestamp()-interval '1 second' | 触发器拒绝（NEW.lease_until<=clock_timestamp()，禁止构造过期租约） | 触发器 | 是 | NOT TESTED |
| T-293 | R14-B01 | E1 published | cp_worker | 终态后任意 UPDATE | 触发器终态拦截拒绝（与时钟函数无关，回归验证） | 触发器 | 是 | NOT TESTED |
| T-294 | R14-B01 | E1 dead | cp_worker | 终态后任意 UPDATE | 拒绝 | 触发器 | 是 | NOT TESTED |
| T-295 | R14-B01 | E1 合法领取后成功投递 | cp_worker | 正常全流程，检查 updated_at | updated_at=trg 写入时刻的 clock_timestamp()，非事务开始时间；与 lease 口径一致 | 触发器 | 是 | NOT TESTED |

#### R14-I01 RLS 递归消除与 DELETE 授权边界

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-296 | R14-I01 | TR1 draft，无 execution | cp_app+U1/U2/U3/U5 | DELETE TR1 | 不再 infinite recursion；函数返回 false，RLS+GRANT 通过→删除成功（四类成员分别验证） | RLS+函数 | 是 | NOT TESTED |
| T-297 | R14-I01 | TR1 cancelled，无 completed execution | cp_app+U1 | DELETE | 成功（status IN draft/cancelled 且函数返回 false） | RLS | 是 | NOT TESTED |
| T-298 | R14-I01 | TR1 有 pending execution EX1（无 completed） | cp_app+U1 | DELETE | 函数只检查 completed→false；但 execution 子表 FK 行存在时由 FK RESTRICT/业务约束阻止（记录实际拦截层），不得残留孤儿 | RLS+FK | 是 | NOT TESTED |
| T-299 | R14-I01 | TR1 有 completed execution | cp_app+U1 | DELETE | fn_transfer_has_completed_execution 返回 true→USING 不通过→0 行删除 | RLS+函数 | 是 | NOT TESTED |
| T-300 | R14-I01 | TR1 approved/executed | cp_app+U1 | DELETE | status 不在 draft/cancelled→拒绝（executed 同时被函数拦截） | RLS | 是 | NOT TESTED |
| T-301 | R14-I01 | TR1 | cp_app+U4（两项目均非成员） | DELETE | OR 项目范围不命中→拒绝 | RLS | 是 | NOT TESTED |
| T-302 | R14-I01 | T2 的调拨 TR2 | cp_app+U6（跨租户） | DELETE | tenant AND 条件失败→拒绝 | RLS | 是 | NOT TESTED |
| T-303 | R14-I01 | 任意 | cp_worker / cp_audit_ro / 无授权角色 | 调用 fn_transfer_has_completed_execution 或 DELETE | EXECUTE 函数权限错误（仅 cp_app 授权）；DELETE 无 GRANT→拒绝 | DAC | 是 | NOT TESTED |
| T-304 | R14-I01 | 函数定义审计 | 安全审计 | 检查 pronamespace/prosecdef/proconfig、pg_proc 权限 | SECURITY DEFINER、owner=cp_migration、search_path=public、PUBLIC 无 EXECUTE；函数仅返回 boolean 不返回行 | 安全审计 | 是 | NOT TESTED |
| T-305 | R14-I01 | 10 条 policy 静态审计 | 安全审计 | 逐 policy 检查引用图 | 仅 delete 调用布尔函数，无 policy 表达式回环；其余 9 条单向引用 transfers，无环 | 静态 | 是 | NOT TESTED |

#### R14-I02 调拨三表冻结与状态机

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-306 | R14-I02 | L1 executed（已有 out/in moves） | cp_app | UPDATE L1 SET quantity=... | fn_check_stl_immutable 拒绝（数量冻结） | 触发器 | 是 | NOT TESTED |
| T-307 | R14-I02 | L1 executed | cp_app | UPDATE source_batch_id / target_batch_id / material_id（逐列） | 各自拒绝（库存事实解释列冻结） | 触发器 | 是 | NOT TESTED |
| T-308 | R14-I02 | L1 executed | cp_app | UPDATE status / idempotency_key / tenant_id / transfer_id | 拒绝（状态单向且终态、幂等键与归属列全状态冻结） | 触发器 | 是 | NOT TESTED |
| T-309 | R14-I02 | L1 cancelled | cp_app | 任意 UPDATE（含改数量、复活为 executed） | 整行冻结拒绝 | 触发器 | 是 | NOT TESTED |
| T-310 | R14-I02 | L1 pending | cp_app | 改 quantity/batch（授权内）；再 pending→executed、pending→cancelled | 修改放行；两条单向迁移成功；反向/互跳拒绝 | 触发器 | 是 | NOT TESTED |
| T-311 | R14-I02 | TR1 executed | cp_app+U1 | UPDATE source_project_id / target_project_id | fn_check_transfer_header_freeze 拒绝 | 触发器 | 是 | NOT TESTED |
| T-312 | R14-I02 | TR1 approved | cp_app+U1 | UPDATE 两端 warehouse_id/project_id | 离开 draft 即冻结，拒绝；需撤回 draft | 触发器 | 是 | NOT TESTED |
| T-313 | R15-I01 | TR1 draft，U1 仅 P1 成员 | cp_app+U1 | 把 target_project_id 改成无权的 P3 | **R15 更正**：RLS WITH CHECK 的 OR 仍成立（NEW.source=P1），单独不能拒绝；必须由 fn_check_transfer_header_freeze 的 OLD/NEW 双端范围校验拒绝（旧 target P2 不在 U1 范围） | 触发器（决定性）+RLS（仅参与方） | 是 | NOT TESTED |
| T-314 | R14-I02 | TR1 | cp_app | 状态机非法迁移（executed→draft、cancelled→executed 等） | 触发器拒绝；合法 draft→approved→executed、→cancelled 放行 | 触发器 | 是 | NOT TESTED |
| T-315 | R14-I02 | 无 | cp_app | 直接 INSERT execution status='completed' | fn_check_execution_status INSERT 分支拒绝（必须 pending 起步） | 触发器 | 是 | NOT TESTED |
| T-316 | R14-I02 | 无 | cp_app | INSERT execution status='cancelled' 或缺 tenant/transfer/line/key | 拒绝（非法起始状态或非空约束） | 触发器 | 是 | NOT TESTED |
| T-317 | R14-I02 | EX1 completed | cp_app | UPDATE tenant_id/transfer_id/transfer_line_id/idempotency_key | 拒绝（四列不可变）；终态整行冻结，改 executed_at 等也拒绝 | 触发器 | 是 | NOT TESTED |
| T-318 | R14-I02 | EX1 pending | cp_app | pending→completed、pending→cancelled | 放行；completed/cancelled 再改状态拒绝 | 触发器 | 是 | NOT TESTED |

#### R14-B05 request_line 不可变与幂等参数一致性

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-319 | R14-B05 | LN1 已回填 fact（reversal_fact_id 非空） | cp_app | 保持 reversal_fact_id 不变，UPDATE request_id/original_fact_id/line_no/idempotency_key/project_id/tenant_id（逐列） | 触发器全部拒绝（R13 早返回缺陷已修）；列级 GRANT 外的列同时在权限层拒绝 | 触发器+DAC | 是 | NOT TESTED |
| T-320 | R14-B05 | LN1 已回填 | cp_app | UPDATE reversal_fact_id 改向另一 fact 或置 NULL | 拒绝（一次性回填，禁止改向/清空） | 触发器 | 是 | NOT TESTED |
| T-321 | R14-B05 | LN1 pending（fact 指针 NULL） | cp_app | 改关键关联列 | 拒绝（pending 同样冻结，不再依赖 fact 是否回填） | 触发器 | 是 | NOT TESTED |
| T-322 | R14-B05 | LN1 pending | cp_app | 合法 NULL→fact 回填，fact 四参数对齐 | 成功；故意制造 fact.reversal_of_id≠original_fact_id 时拒绝 | 触发器 | 是 | NOT TESTED |
| T-323 | R14-B05 | 权限审计 | 安全审计 | 检查 request_lines 的 GRANT | cp_app 仅 SELECT/INSERT + UPDATE(reversal_fact_id,status)；cp_worker/cp_audit_ro/PUBLIC 无写权、无 DELETE | DAC | 是 | NOT TESTED |
| T-324 | R14-B05 | 同键 K1 既有 line+fact（参数集 P） | cp_app | 用相同 K1 但 amount 不同重提，ON CONFLICT DO NOTHING 后读回 | 9 参数比对发现 amount 不一致→冲突拒绝（409 语义），不静默返回旧 fact、不覆盖 | 应用+SQL | 是 | NOT TESTED |
| T-325 | R14-B05 | 同键 K1 | cp_app | 同键同 9 参数重试 | 幂等读回返回既有 line/fact，200 语义，无新增行 | 应用+SQL | 是 | NOT TESTED |
| T-326 | R14-B05 | 两会话同键 K1 并发 | cp_app ×2 | 并发 FOR UPDATE+INSERT，制造参数不一致 | 唯一约束 23505 兜底；参数不一致者冲突拒绝；EXISTS 预检缺失时结论不变（证明唯一性靠 UNIQUE 非 EXISTS） | 并发 | 是 | NOT TESTED |
| T-327 | R14-B05 | 跨租户 T2 | cp_app+U6 | 用 T1 的键/事实操作 | 复合键含 tenant_id + RLS tenant AND 拒绝跨租户 | RLS | 是 | NOT TESTED |
| T-328 | R14-B05 | 角色继承审计 | 安全审计 | pg_auth_members 核查 | 不存在 cp_app/cp_worker 互授或继承 PUBLIC 写权；FUNCTION 权限最小 | 安全审计 | 是 | NOT TESTED |

---

## Round 15 新增测试（基线 27a51b8；T-329 起）

> 全部为设计/静态或待执行用例，状态一律 **NOT TESTED**；不得把静态检查写成真实 PostgreSQL PASS。
> 角色：U1={P1}、U2={P2}、U3={P1,P2}、U4={}、U5=GUC company_admin、U6=T2 租户用户。

#### R15-I01 调拨表头第三项目越权

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-329 | R15-I01 | TR1 draft P1→P2 | cp_app+U1 | UPDATE remark/其他非端点列 + status 不变 | 允许（RLS OR 参与方；触发器等值放行） | RLS+触发器 | 是 | NOT TESTED |
| T-330 | R15-I01 | TR1 draft P1→P2 | cp_app+U1 | UPDATE target_project_id=P3（P3 无权） | header 触发器拒绝（旧 target P2 + 新 target P3 双端不满足） | 触发器 | 是 | NOT TESTED |
| T-331 | R15-I01 | TR1 draft P1→P2 | cp_app+U2 | UPDATE source_project_id=P3 | 拒绝（旧 source P1 不在 U2 范围） | 触发器 | 是 | NOT TESTED |
| T-332 | R15-I01 | TR1 draft P1→P2 | cp_app+U1 | 同时改 source=P2、target=P1（反向） | 拒绝（OLD 两端不都在 U1 范围） | 触发器 | 是 | NOT TESTED |
| T-333 | R15-I01 | TR1 draft P1→P2 | cp_app+U3 | 同 T-332 反向改写 | 允许（OLD/NEW 两端均在 U3 范围；仓库归属校验通过时） | 触发器 | 是 | NOT TESTED |
| T-334 | R15-I01 | TR1 draft P1→P2 | cp_app+U2 | 仅改 target_warehouse_id（仍在 P2） | 拒绝（U2 不管理旧 source P1，双端不满足） | 触发器 | 是 | NOT TESTED |
| T-335 | R15-I01 | TR1 draft P1→P2 | cp_app+U1 | 仅改 source_warehouse_id（仍在 P1） | 拒绝（U1 不管理旧 target P2；PD-16 fail-closed） | 触发器 | 是 | NOT TESTED |
| T-336 | R15-I01 | TR1 draft P1→P2，U5 管理员 | cp_app+U5 | 改 target=P3 + 合法 P3 仓库 | 允许（公司管理员独立授权） | 触发器 | 是 | NOT TESTED |
| T-337 | R15-I01 | TR1 draft P1→P2 | cp_app+U4（无项目） | 任意 UPDATE | RLS USING 拒绝，0 行 | RLS | 是 | NOT TESTED |
| T-338 | R15-I01 | TR1 draft P1→P2 | cp_app+U6（跨租户） | UPDATE / DELETE | RLS tenant AND 拒绝，0 行 | RLS | 是 | NOT TESTED |
| T-339 | R15-I01 | TR1 draft 已有一条 cancelled execution | cp_app+U3 | 改 target_project_id=P2（同值）/P1 | 存在任何执行记录→header 触发器拒绝端点变更 | 触发器 | 是 | NOT TESTED |
| T-340 | R15-I01 | TR1 approved P1→P2 | cp_app+U3 | 改任一端点 | 拒绝（非 draft→draft） | 触发器 | 是 | NOT TESTED |
| T-341 | R15-I01 | TR1 executed/cancelled | cp_app+U3/U5 | 改任一端点 | 终态冻结拒绝 | 触发器 | 是 | NOT TESTED |
| T-342 | R15-I01 | TR1 draft P1→P2 | cp_app+U3 | 改 target_project_id=P3 + 将 target_warehouse 指向 P1 项目仓 | 项目仓-项目归属校验拒绝 | 触发器 | 是 | NOT TESTED |
| T-343 | R15-I01 | 新建调拨，U1 仅 P1 | cp_app+U1 | INSERT P1→P2 draft（单侧发起） | 允许（RLS insert OR，仅发起申请） | RLS | 是 | NOT TESTED |
| T-344 | R15-I01 | TR1 approved P1→P2，无已执行明细 | cp_app+U1 | UPDATE status=cancelled | 允许（不改端点；取消边界通过） | RLS+触发器 | 是 | NOT TESTED |

#### R15-I02 SECURITY DEFINER 辅助函数探测

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-345 | R15-I02 | TR1 P1→P2，EX1 completed | cp_app+U1 | `SELECT fn_transfer_has_completed_execution(T1,TR1)` | 返回 TRUE（真实事实，U1 为参与方） | DEFINER | 是 | NOT TESTED |
| T-346 | R15-I02 | TR1 P1→P2，无 completed | cp_app+U1 | 同上 | 返回 FALSE（真实事实） | DEFINER | 是 | NOT TESTED |
| T-347 | R15-I02 | TR9 P3→P4，EX9 completed | cp_app+U1 | 传入 TR9 | 返回 TRUE 常量（无权，fail-closed；不泄露真实存在性） | DEFINER | 是 | NOT TESTED |
| T-348 | R15-I02 | T2 租户调拨 TR8 | cp_app+U1（T1） | 传入 p_tenant_id=T2, TR8 | 返回 TRUE 常量（租户不一致，fail-closed） | DEFINER | 是 | NOT TESTED |
| T-349 | R15-I02 | T1/TR1 | cp_app | 不设置 app.tenant_id 直接调用 | 返回 TRUE（NULL 上下文 fail-closed） | DEFINER | 是 | NOT TESTED |
| T-350 | R15-I02 | T1/TR1 | cp_app | 设置 app.project_scope='{}' 调用 | 返回 TRUE（空 scope 且非管理员） | DEFINER | 是 | NOT TESTED |
| T-351 | R15-I02 | T1/TR1 | cp_app | 伪造 app.tenant_id=T2 后传入 T2/TR8 | 若未伪造 scope 仍返回 TRUE；若同时伪造 scope 属凭据泄露信任边界，文档明确不放大；记录审计 | DEFINER+威胁模型 | 是 | NOT TESTED |
| T-352 | R15-I02 | T1/TR1 | cp_worker | 直接调用 | 42501 permission denied（无 EXECUTE） | DAC | 是 | NOT TESTED |
| T-353 | R15-I02 | T1/TR1 | cp_audit_ro | 直接调用 | 42501 permission denied | DAC | 是 | NOT TESTED |
| T-354 | R15-I02 | T1/TR1 | PUBLIC | 直接调用 | 42501 permission denied（PUBLIC 已 REVOKE） | DAC | 是 | NOT TESTED |
| T-355 | R15-I02 | T1/TR1 | cp_admin | 直接调用 | 42501（cp_admin 无 EXECUTE、无表级 DML；BYPASSRLS 不等于可调用） | DAC | 是 | NOT TESTED |
| T-356 | R15-I02 | TR1 draft 且 EX1 completed（构造） | cp_app+U1 | DELETE stock_transfers WHERE id=TR1 | policy 内调用函数返回 TRUE → NOT TRUE 为假 → 拒绝；同时想在 policy 内回引 executions 的递归已不存在 | RLS+DEFINER | 是 | NOT TESTED |

#### R15-I03 调拨明细与库存流水原子一致性

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-357 | R15-I03 | L1 pending | cp_app | UPDATE status='executed', quantity=新值（同语句） | fn_check_stl_immutable 拒绝（状态迁移不得改业务字段） | 触发器 | 是 | NOT TESTED |
| T-358 | R15-I03 | L1 pending | cp_app | UPDATE status='executed', source_batch_id=新值 | 拒绝 | 触发器 | 是 | NOT TESTED |
| T-359 | R15-I03 | L1 pending | cp_app | UPDATE status='executed', target_batch_id=新值 | 拒绝 | 触发器 | 是 | NOT TESTED |
| T-360 | R15-I03 | L1 pending | cp_app | UPDATE status='executed', material_id=新值 | 拒绝 | 触发器 | 是 | NOT TESTED |
| T-361 | R15-I03 | L1 pending，无 execution/moves | cp_app | 单独 UPDATE status='executed' | 提交时 fn_check_stl_execution_consistency 拒绝（completed execution 数=0） | 延迟触发器 | 是 | NOT TESTED |
| T-362 | R15-I03 | EX1 completed，仅 out 流水 | cp_app | 提交 | T7 拒绝（out=1,in=0），整事务回滚 | 延迟触发器 | 是 | NOT TESTED |
| T-363 | R15-I03 | EX1 completed，仅 in 流水 | cp_app | 提交 | T7 拒绝（out=0,in=1） | 延迟触发器 | 是 | NOT TESTED |
| T-364 | R15-I03 | EX1 completed，out/in 数量不同 | cp_app | 提交 | T7 拒绝（数量不一致） | 延迟触发器 | 是 | NOT TESTED |
| T-365 | R15-I03 | EX1 completed，out/in 项目与调拨单不一致 | cp_app | 提交 | T7 拒绝（流水项目≠表头来源/目标项目） | 延迟触发器 | 是 | NOT TESTED |
| T-366 | R15-I03 | EX1 执行中途 SQL 异常 | cp_app | 事务 ABORT | 无部分流水、无 executed 明细；延迟触发器不触发，回滚干净 | 事务 | 是 | NOT TESTED |
| T-367 | R15-I03 | 两会话同时执行 L1 | cp_app ×2 | 各自插入 pending EX、out/in，置 completed | 第二个 completed 命中 uq_ste_completed_per_line 23505，整事务回滚；仅一个成功 | 并发 | 是 | NOT TESTED |
| T-368 | R15-I03 | L1 pending | cp_app | UPDATE status='cancelled', quantity=新值 | 拒绝（状态迁移不得改业务字段） | 触发器 | 是 | NOT TESTED |
| T-369 | R15-I03 | L1 cancelled | cp_app | 为 L1 插入 execution= pending + out 流水 | fn_check_move_project 拒绝（明细非 pending） | 触发器 | 是 | NOT TESTED |
| T-370 | R15-I03 | L1 executed | cp_app | UPDATE 任意业务字段（unit_cost/line_no 等） | 拒绝（终态整行业务字段冻结） | 触发器 | 是 | NOT TESTED |
| T-371 | R15-I03 | L1 pending，EX1 pending | cp_app | 先改动 L1 quantity 再插流水 | 流水插入时按最终 quantity 校验；若流水数量≠最终 quantity，提交时 T7 拒绝 | 触发器 | 是 | NOT TESTED |
| T-372 | R15-I03 | EX1 completed | cp_app | 再插入第二条 out 流水 | uq_stock_moves_transfer_execution 23505 或 fn_check_move_project 拒绝（execution 非 pending） | 唯一索引/触发器 | 是 | NOT TESTED |
| T-373 | R15-I03 | L1 executed 但无 executed 表头 | cp_app | 提交 | T7 校验明细 executed 通过；表头 executed 非必须（PD-17 OPEN）；不得把表头状态当流水前置条件 | 触发器 | 是 | NOT TESTED |
| T-374 | R15-I03 | TR1 approved 且有 executed L1 | cp_app+U1 | UPDATE TR1 status='cancelled' | header freeze 拒绝（存在 executed 明细/流水） | 触发器 | 是 | NOT TESTED |
| T-375 | R15-I03 | TR1 approved 且有 pending L1 | cp_app+U1 | UPDATE TR1 status='executed' | header freeze 拒绝（存在 pending 明细） | 触发器 | 是 | NOT TESTED |
| T-376 | R15-I03 | TR1 approved，全部明细 cancelled | cp_app+U1 | UPDATE TR1 status='executed' | 拒绝（无 executed 明细） | 触发器 | 是 | NOT TESTED |
| T-377 | R15-I03 | L1 pending | cp_app | 先 UPDATE status='executed' 再插流水 | fn_check_move_project 拒绝（明细非 pending），强制"流水先于状态"的唯一时序 | 触发器 | 是 | NOT TESTED |
| T-378 | R15-I03 | EX1 pending，L1 pending | cp_app | 先 UPDATE EX1 completed 再插流水 | fn_check_move_project 拒绝（execution 非 pending）；须按 pending→流水→completed→line executed 顺序 | 触发器 | 是 | NOT TESTED |
| T-401 | R15-I03 | TR1 approved/executed/cancelled，无新明细 | cp_app+参与方 | INSERT 新 stock_transfer_lines（合法字段） | fn_check_stl_immutable INSERT 分支拒绝（仅 draft 可新增明细，防止审批后追发绕过审批） | 触发器 | 是 | NOT TESTED |
| T-402 | R15-I03 | TR1 approved P1→P3，L1 pending | cp_app+U1（仅 P1） | INSERT stock_transfer_executions（pending） | fn_check_execution_status 拒绝（跨项目执行要求两端范围或管理员；阻断发起→自行审批→自行执行） | 触发器 | 是 | NOT TESTED |
| T-403 | R15-I03 | TR1 approved P1→P3，L1 pending | cp_app+U3 或 U5 | INSERT stock_transfer_executions（pending） | 允许（同时具备两端范围或公司管理员） | 触发器 | 是 | NOT TESTED |

#### R15-B05 九参数幂等读回与 request_line 状态机

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-379 | R15-B05 | 键 K1 既有 line+fact，参数集 P | cp_app | 用 K1 + 完全相同 9 参数重试，执行 R15 读回 SQL | 所有 eq_* 为真、fact 方向为 reversal、ABS 相等 → 幂等返回 fact_id（200），无新增行 | 应用+SQL | 是 | NOT TESTED |
| T-380 | R15-B05 | 同 T-379 | cp_app | 同 K1，amount 改为 P.amount+1 | eq_amount/eq_fact_amount_abs 为假 → 409，不覆盖、不静默返回 | 应用+SQL | 是 | NOT TESTED |
| T-381 | R15-B05 | 同 T-379 | cp_app | 同 K1，qty 不同 | eq_qty/eq_fact_qty_abs 为假 → 409 | 应用+SQL | 是 | NOT TESTED |
| T-382 | R15-B05 | 同 T-379 | cp_app | 同 K1，project_id 不同 | eq_project_id/eq_fact_project_id 为假 → 409 | 应用+SQL | 是 | NOT TESTED |
| T-383 | R15-B05 | 同 T-379 | cp_app | 同 K1，original_fact_id 不同 | eq_original_fact_id/eq_fact_reversal_of_id 为假 → 409 | 应用+SQL | 是 | NOT TESTED |
| T-384 | R15-B05 | 同 T-379 | cp_app | 构造 line 存在但 fact 被删（外键/测试夹具） | fact_exists=false → fail-closed 错误，不继续写入 | 应用+SQL | 是 | NOT TESTED |
| T-385 | R15-B05 | fact.amount=-100，line.reversal_amount=100 | cp_app | 执行读回 SQL | fact_amount_negative=true、ABS 相等=true；若 fact 为正数则 eq/方向布尔为假 → 拒绝 | SQL | 是 | NOT TESTED |
| T-386 | R15-B05 | 两会话同键 K1 并发 | cp_app ×2 | 并发 INSERT | UNIQUE(tenant_id,idempotency_key) 23505 兜底；不依赖 EXISTS 预检 | 并发 | 是 | NOT TESTED |
| T-387 | R15-B05 | LN1 pending | cp_app | UPDATE status='completed'，reversal_fact_id 仍 NULL | 触发器拒绝（completed 必须回填 fact） | 触发器 | 是 | NOT TESTED |
| T-388 | R15-B05 | LN1 pending | cp_app | 同语句回填 fact + status='completed'（四层对齐） | 允许；completed ⇔ fact 非空 | 触发器 | 是 | NOT TESTED |
| T-389 | R15-B05 | LN1 pending，fact 已回填（构造） | cp_app | UPDATE status='cancelled' | 拒绝（已回填 fact 取消 fail-closed，PD-18 OPEN） | 触发器 | 是 | NOT TESTED |
| T-390 | R15-B05 | LN1 pending，无 fact | cp_app | UPDATE status='cancelled' / status='failed' | 允许；cancelled/failed 终态后任何修改拒绝 | 触发器 | 是 | NOT TESTED |
| T-391 | R15-B05 | LN1 completed/cancelled/failed | cp_app | UPDATE status 或 reversal_fact_id/amount/qty | 拒绝（终态冻结） | 触发器 | 是 | NOT TESTED |
| T-392 | R15-B05 | 无 | cp_app | INSERT line 直接 status='completed' 或带 fact | 拒绝（INSERT 必须 pending 且 fact 为 NULL） | 触发器 | 是 | NOT TESTED |
| T-393 | R15-B05 | LN1 pending→completed | cp_app | 非法迁移（completed→pending、cancelled→completed 等） | 拒绝（单向状态机） | 触发器 | 是 | NOT TESTED |
| T-394 | R15-B05 | 权限审计 | 安全审计 | 检查 request_lines 与函数 GRANT | cp_app 仅 SELECT/INSERT + UPDATE(reversal_fact_id,status)；无 DELETE；复制角色继承 PUBLIC 无写权 | DAC | 是 | NOT TESTED |

#### R15 横向复核

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-395 | R15-复核 | Outbox 租约 | cp_worker | 两 worker 并发领取 clock_timestamp 租约 | 仅一个领取成功；租约过期 reclaim 条件仍用 clock_timestamp | 并发 | 是 | NOT TESTED |
| T-396 | R15-复核 | Outbox Worker 列级授权 | 安全审计 | 检查 outbox GRANT/REVOKE | cp_worker 仅列级 SELECT/UPDATE；无 DELETE；FUNCTION 最小 EXECUTE | DAC | 是 | NOT TESTED |
| T-397 | R15-复核 | 调拨三表全部 policy | 安全审计 | pg_policies 比对 | select/insert/update/delete 四命令完整；FORCE RLS 均启用；无循环引用未用函数化 | 静态 | 是 | NOT TESTED |
| T-398 | R15-复核 | 58 条 FK | 静态审计 | 04 §6.5 清单 vs DDL | 数量、列序、目标唯一键与 R13 修正值一致；未因 R15 新增/删除 FK | 静态 | 是 | NOT TESTED |
| T-399 | R15-复核 | 05 唯一键总表 | 静态审计 | 交叉核对 | 所有被引用唯一键存在；`uq_ste_completed_per_line` 为部分唯一索引、非 FK 目标，不入被引用唯一键表 | 静态 | 是 | NOT TESTED |
| T-400 | R15-复核 | 08 成本归集与 14 Backlog | 静态审计 | 交叉核对 | 九参数规则、状态机、R15-C01~C08 与 04/05 一致；PD-06/11/12/13/14/15/16/17/18 全部 OPEN | 静态 | 是 | NOT TESTED |

> Round 14 编号区间 **T-287~T-328（42 条）**，与历史编号无重复（前序最大 T-286）。全部为设计层测试计划，真实 PostgreSQL 16 未执行，状态统一 **NOT TESTED**；T-288~T-290、T-326 为并发/锁等待时序用例，须在真实数据库双会话环境验证，不得以静态审查结论替代。

---

## Round 16 新增测试（基线 10b0a83；T-404~T-448）

> 全部为设计/静态或待执行用例，状态一律 **NOT TESTED**；真实 PostgreSQL 16 未执行，不得把静态 SQL 复核写成 PASS。
> 角色：U1={P1}、U2={P2}、U3={P1,P2}、U4={}、U5=上下文 `role_scope='company_admin'`、U6=T2 租户用户。
> 上下文测试需要 `pgcrypto`、`security.app_context_secrets` 中预置各角色引导密钥哈希、测试夹具持有明文密钥；未具备时标记 BLOCKED，不得伪造 PASS。

#### R16-I01 SECURITY DEFINER 上下文真实性

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-404 | R16-I01 | T1/P1 用户 | cp_app | 用正确引导密钥 `fn_context_open(T1,U1,{P1},'member')`，`set_config('app.context_token',token,true)`，查 P1 数据 | 返回 token；`fn_current_tenant_id=T1`、scope={P1}；RLS 允许 P1 行 | DEFINER+RLS | 是 | NOT TESTED |
| T-405 | R16-I01 | 无 token | cp_app | 只 `SET app.tenant_id=T2`，查 T2 数据 | 0 行；helpers 返回 NULL；不因设置 tenant GUC 获得授权 | RLS | 是 | NOT TESTED |
| T-406 | R16-I01 | 无 token | cp_app | 只 `SET app.project_scope='P2'`，查/写 P2 | 0 行 / 写入拒绝；helpers scope 为 NULL | RLS | 是 | NOT TESTED |
| T-407 | R16-I01 | 无 token | cp_app | 同时 `SET app.tenant_id=T2, app.project_scope='P2'` | 仍 0 行/拒绝；tenant+scope 同时伪造无效 | RLS | 是 | NOT TESTED |
| T-408 | R16-I01 | 有效 member token（scope={P1}） | cp_app | 再 `SET app.role_scope='company_admin'`，跨项目写 P2 | `fn_is_company_admin=false`；跨项目写入被拒；role 只来自 registry | 上下文+RLS | 是 | NOT TESTED |
| T-409 | R16-I01 | 无 token | cp_app | 直接 `SELECT fn_transfer_has_completed_execution(T1,TR1)` | 返回 TRUE（fail-closed 哨兵），不泄露真实执行事实；不因缺上下文放行 | DEFINER | 是 | NOT TESTED |
| T-410 | R16-I01 / HOLD-001 | 事务 A 内 token ttl=1s | cp_app | 1) 在事务 A 内打开 TTL=1s token；2) 等待 >1s；3) **不结束事务 A**；4) 在事务 A 内执行下一条独立 SQL 查询 | `fn_current_context()` 返回空；RLS 0 行或写入拒绝（fail-closed）；证明 TTL 使用 `statement_timestamp()` 而非事务开始的 `now()` | 上下文/时间 | 是 | NOT TESTED |
| T-411 | R16-I01 | token 在事务 A 打开并提交 | cp_app | 事务 B 复用同一 `app.context_token` | `xact_id` 不匹配 → 0 行/拒绝；提交后上下文失效 | 上下文 | 是 | NOT TESTED |
| T-412 | R16-I01 | token 在事务中打开后 ROLLBACK | cp_app | 回滚后使用同一 token | registry 行被回滚删除 → 0 行/拒绝；回滚后上下文失效 | 上下文 | 是 | NOT TESTED |
| T-413 | R16-I01 | 连接池会话 A 打开并归还，会话 B 复用同 backend | cp_app | B 设置 A 的旧 token 查询 | `xact_id` 不同（且 RESET ALL）→ 0 行；不继承前一租户上下文 | 上下文/连接池 | 是 | NOT TESTED |
| T-414 | R16-I01 | T1/TR1 | cp_worker / cp_audit_ro / cp_admin | 分别直接调用 `fn_transfer_has_completed_execution` | 均 42501（无 EXECUTE）；三者不得因上下文能力获得该函数权限 | DAC | 是 | NOT TESTED |
| T-415 | R16-I01 | T1/TR1 | PUBLIC / 无授权角色 | 直接调用函数 | 42501（PUBLIC 已 REVOKE；SET ROLE 不产生 EXECUTE） | DAC | 是 | NOT TESTED |
| T-416 | R16-I01 | T1/TR1 P1→P2，U3 有效 token | cp_app | 调用 `fn_transfer_has_completed_execution` | 返回真实 EXISTS（U3 为参与方）；正常成员仍可正确调用 | DEFINER | 是 | NOT TESTED |
| T-417 | R16-I01 | T1/TR9 P3→P4，U1 有效 token（仅 P1） | cp_app | 调用函数传 TR9；再尝试 DELETE TR9 | 返回 TRUE 常量（无权 fail-closed）；DELETE 被 policy 拒绝；无法探测 P3/P4 执行事实 | DEFINER+RLS | 是 | NOT TESTED |
| T-418 | R16-I01 | TR1 draft，EX1 completed | cp_app+U1 | 直接调用函数；再 `DELETE stock_transfers WHERE id=TR1` | 两条路径使用同一 `fn_current_*` 已验证上下文；直接调用与 policy 内调用结论一致（均 TRUE→删除拒绝）；伪造 GUC 不改变结果 | DEFINER+RLS | 是 | NOT TESTED |

#### R16-B01 四层关系双向闭合

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-419 | R16-B01 | request/line/fact 正常 | cp_app | 按 Step1~6 插入并回填，COMMIT | line.completed、指针=fact.id、request/original/fact/项目/键全一致；提交成功 | 触发器 | 是 | NOT TESTED |
| T-420 | R16-B01 | 只有 line，无 fact | cp_app | 保持 pending 提交；或把 request 置 completed | pending+无 fact 允许提交（中间态）；若 request 完成而无 fact → fail-closed 拒绝 | 延迟触发器 | 是 | NOT TESTED |
| T-421 | R16-B01 | line+fact 已插入，line.reversal_fact_id 仍 NULL | cp_app | COMMIT | `fn_check_reversal_closure` 拒绝（fact 存在但指针为空），整事务回滚 | 延迟触发器 | 是 | NOT TESTED |
| T-422 | R16-B01 | line 指针指向另一条 fact（键不同） | cp_app | UPDATE line 回填错误 fact | 立即触发器键/字段不一致拒绝；即使绕过，COMMIT 闭合也拒绝 | 触发器 | 是 | NOT TESTED |
| T-423 | R16-B01 | fact 已存在，line.status 仍 pending | cp_app | COMMIT | 延迟闭合拒绝（fact 存在但 line 非 completed） | 延迟触发器 | 是 | NOT TESTED |
| T-424 | R16-B01 | fact.reversal_request_id ≠ line.request_id | cp_app | INSERT fact / 回填 | 立即触发器拒绝；COMMIT 闭合亦拒绝 | 触发器 | 是 | NOT TESTED |
| T-425 | R16-B01 | fact.reversal_of_id ≠ line.original_fact_id | cp_app | INSERT fact / 回填 | 立即触发器拒绝（双向引用不一致） | 触发器 | 是 | NOT TESTED |
| T-426 | R16-B01 | fact.idempotency_key ≠ line.idempotency_key | cp_app | INSERT fact / 回填 | 按键找不到 line 或回填键不一致 → 拒绝 | 触发器 | 是 | NOT TESTED |
| T-427 | R16-B01 | line 在 T1，指针 fact 在 T2 | cp_app | UPDATE line.reversal_fact_id 指向 T2 fact | 复合 FK `(tenant_id,reversal_fact_id)` + 触发器同租户查询拒绝 | FK+触发器 | 是 | NOT TESTED |
| T-428 | R16-B01 | 同一 line 已有一条 fact | cp_app | 插入第二条 fact（不同 ID/同键或异键） | 同键 23505；异键找不到 line/line 已绑定 → 拒绝；一 line 一 fact | 唯一约束+触发器 | 是 | NOT TESTED |
| T-429 | R16-B01 | fact F 已被 line L1 引用 | cp_app | 让 line L2 指向 F | L2 键与 F 键不一致 → 拒绝；一 fact 一 line | 触发器 | 是 | NOT TESTED |
| T-430 | R16-B01 | line.status='completed'，指针 NULL | cp_app | UPDATE/INSERT 直接构造该状态 | `fn_check_reversal_line_status` 立即拒绝；COMMIT 也拒绝 | 触发器 | 是 | NOT TESTED |
| T-431 | R16-B01 | line cancelled/failed，仍存在 fact | cp_app | COMMIT | 状态机/延迟闭包拒绝（终态不得有 fact/指针） | 触发器 | 是 | NOT TESTED |
| T-432 | R16-B01 | 两会话同键并发插入 fact | cp_app ×2 | 并发 INSERT | `UNIQUE(tenant_id,idempotency_key)` 23505，仅一个成功；不依赖 EXISTS | 并发 | 是 | NOT TESTED |
| T-433 | R16-B01 | 事务中途插入 fact 后异常/ROLLBACK | cp_app | ABORT 事务 | 无部分闭合事实、无半回填 line；延迟触发器不留下残留 | 事务 | 是 | NOT TESTED |

#### R16-B02 金额与数量一致性

| 编号 | 缺陷 | 初始数据 | 角色 | SQL 操作 | 预期结果 | 层级 | 真实 PG | 状态 |
|---|---|---|---|---|---|---|---|---|
| T-434 | R16-B02 | line amount=100,qty=10；fact amount=-100,qty=-10 | cp_app | 正常插入并完成 | 通过；`ABS(fact.amount)=100`、`ABS(fact.qty)=10` | 触发器+CHECK | 是 | NOT TESTED |
| T-435 | R16-B02 | line amount=100；fact amount=-120 | cp_app | INSERT fact | 立即触发器拒绝（ABS 不一致） | 触发器 | 是 | NOT TESTED |
| T-436 | R16-B02 | line qty=10；fact qty=-12 | cp_app | INSERT fact | 立即触发器拒绝 | 触发器 | 是 | NOT TESTED |
| T-437 | R16-B02 | line amount=100；fact amount=+100 | cp_app | INSERT fact | `chk_actual_costs_amount_sign` / 触发器拒绝（方向错误） | CHECK+触发器 | 是 | NOT TESTED |
| T-438 | R16-B02 | line qty=10；fact qty=+10 | cp_app | INSERT fact | CHECK / 触发器拒绝（方向错误） | CHECK+触发器 | 是 | NOT TESTED |
| T-439 | R16-B02 | amount 正确、qty 错误 | cp_app | INSERT fact | 拒绝（qty ABS 不一致） | 触发器 | 是 | NOT TESTED |
| T-440 | R16-B02 | qty 正确、amount 错误 | cp_app | INSERT fact | 拒绝（amount ABS 不一致） | 触发器 | 是 | NOT TESTED |
| T-441 | R16-B02 | line pending，fact 已存在 | cp_app | `UPDATE line SET reversal_fact_id=..., status='completed', reversal_amount=120` | `fn_check_reversal_line_status` 拒绝（同语句改金额） | 触发器 | 是 | NOT TESTED |
| T-442 | R16-B02 | 同 T-441 | cp_app | 同语句改 reversal_qty=12 | 拒绝（同语句改数量） | 触发器 | 是 | NOT TESTED |
| T-443 | R16-B02 | fact 已生成，line 仍 pending | cp_app | `UPDATE line SET reversal_amount=120` | 立即触发器拒绝（已生成 fact 后禁止改金额） | 触发器 | 是 | NOT TESTED |
| T-444 | R16-B02 | 同 T-443 | cp_app | `UPDATE line SET reversal_qty=12` | 拒绝（已生成 fact 后禁止改数量） | 触发器 | 是 | NOT TESTED |
| T-445 | R16-B02 | line completed | cp_app | UPDATE reversal_amount/reversal_qty | 终态冻结拒绝 | 触发器 | 是 | NOT TESTED |
| T-446 | R16-B02 | 两会话同键、amount 不同 | cp_app ×2 | 并发 INSERT | UNIQUE 23505 仅一个成功；失败方参数不一致 → 409；不覆盖 | 并发 | 是 | NOT TESTED |
| T-447 | R16-B02 | 两会话同键、qty 不同 | cp_app ×2 | 并发 INSERT | 同上；不得产生两条金额/数量不一致事实 | 并发 | 是 | NOT TESTED |
| T-448 | R16-B02 | 事务中创建 fact 后改 line 金额/数量再 ROLLBACK | cp_app | ABORT | 回滚后无 fact、无被篡改 line；不得留下金额/数量不一致的持久化事实 | 事务 | 是 | NOT TESTED |
| T-449 | HOLD-001 TTL-01 | 事务 A 内 token ttl=1s；`now()` vs `statement_timestamp()` | cp_app | 同一事务等待 >1s 后比较两个时间函数并查询上下文 | `now()` 仍为事务开始时间；`statement_timestamp()` 已推进；token 判定过期；证明修复点在语句时钟 | 上下文/时间 | 是 | NOT TESTED |
| T-450 | HOLD-001 TTL-01 | `clock_timestamp()` volatility 对照 | cp_app / 设计审查 | 同一事务内连续调用 `clock_timestamp()`、`statement_timestamp()`、`now()` | `clock_timestamp()` 实时变化且为 VOLATILE；`statement_timestamp()` 语句内稳定；说明若改用 clock_timestamp 必须把函数改 VOLATILE | 上下文/时间 | 是 | NOT TESTED |
| T-451 | HOLD-001 AUDIT-01 | 方案 A：cp_audit_ro 无 BYPASSRLS | cp_audit_ro | A 跨租户；B 同租户跨项目；C 无上下文；D 写权限；E 合法项目读取（子场景见下） | A/B/C 0 行且上下文 helper fail-closed；D 全部 42501；E 允许读取 P1；审计只读不得绕过 RLS | 权限/RLS | 是 | NOT TESTED |
| T-452 | HOLD-001 AUDIT-01 | 方案 B：BYPASSRLS 审计导出（未批准，条件测试） | cp_audit_ro-export | 使用独立凭据跨租户 SELECT 授权范围；检查导出授权、使用记录、异常告警 | 仅授权范围可读；无写权限；使用记录/告警存在；证明独立凭据与审计边界；方案 B 未批准前仅作设计验证 | 权限/审计 | 是 | NOT TESTED |

**T-451 子场景（同一主编号 T-451，全部 NOT TESTED）：**

- **T-451-A 跨租户隔离**：租户 A 有效审计上下文 SELECT 租户 B 业务数据 → **0 行**。
- **T-451-B 同租户跨项目隔离**：租户 A、项目 P1 有效审计上下文 SELECT 同租户项目 P2 数据 → **0 行**。
- **T-451-C 无有效上下文**：cp_audit_ro 不带有效上下文 token SELECT 业务数据 → **0 行**，所有上下文 helper fail-closed。
- **T-451-D 写权限隔离**：INSERT/UPDATE/DELETE → 数据库权限层拒绝，**SQLSTATE 42501**。
- **T-451-E 合法项目读取**：租户 A、项目 P1 有效审计上下文 SELECT 项目 P1 数据 → **允许读取**。

**T-272 修订说明（2026-12-07）：** 原预期“SELECT 跨项目行：BYPASSRLS 可读全部行用于审计”随负责人 AUDIT-D1 批准方案 A 而失效；现改为无 BYPASSRLS、RLS 限 tenant/project、同租户跨项目与跨租户均 0 行、合法项目内 SELECT 允许。T-238（UPDATE 拒绝）、T-303（函数/DELETE 拒绝）、T-353/T-414（EXECUTE 拒绝）等只读权限拒绝预期仍然正确，未改。历史旧预期保留于审计证据中，不删除。

> Round 16 编号区间 **T-404~T-448（45 条）**，与历史编号无重复（Round 15 最大 T-403）。全部为设计层测试计划，真实 PostgreSQL 16 未执行，状态统一 **NOT TESTED**；T-405~T-413、T-432、T-446/T-447 需双会话/连接池环境，T-410/T-411/T-412 需真实事务与时间推进，不得以静态审查替代。
>
> **HOLD-001 增补 T-449~T-452（4 条）**：T-449/T-450 验证 TTL 语句时钟与 volatility；T-451 验证方案 A 的 RLS 隔离（**必测**）；T-452 为方案 B 的条件设计测试（**未来条件测试，不构成当前实施要求**）。全部 **NOT TESTED**。
>
> **当前全量统计（截至负责人决定 AUDIT-D1 方案 A）：** T-001~T-452 共 **452 条**；已执行 **0**；通过 **0**；失败 **0**；跳过 **0**；**NOT TESTED 452**。真实 PostgreSQL 16 测试 **0**；GitHub Actions **0 次运行（UNVERIFIED / NOT RUN）**。不得把 452 条写成通过。
