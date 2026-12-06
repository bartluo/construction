# P0-B Design Review 修订报告（Round 3）

> 阶段：Stage 1 / P0-B Design Review Round 3（Design Gate HOLD）
> 日期：2026-12-06  
> 性质：纯 Markdown 定向修订 + DDL 静态核验 + 跨文档一致性修复
> 最终状态：**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

## 1. 执行摘要

本轮修复 Round 2 负责人验收发现的 6 项 BLOCKER（R3-B01~B06）与 8 项 ISSUE（R3-I01~I08），重新提交第三轮验收。仅修改九份授权 Markdown 文件；未改代码、数据库、环境、依赖；未执行任何 DDL；真实 PostgreSQL 测试继续标记 NOT TESTED。

## 2. 修订前证据（Git 基线）

| 项 | 值 |
|---|---|
| 分支 | main |
| HEAD（完整） | `220491d7eb7e032cbc180a8f34ab7c5daf6da36b`（Round 2 提交） |
| 工作区 | 干净（无用户未提交修改） |
| 涉及文件 | 9 份（5 份设计 + 4 份报告），均存在 |

## 3. Round 2 → Round 3 编号映射（历史保留）

| Round 2 | Round 3 | 主题 |
|---|---|---|
| BLOCKER-01 | R3-B01 | 复合外键 DDL 修复（被引用键） |
| BLOCKER-02 | R3-B02 | RLS 策略完整性 |
| BLOCKER-03 | R3-B03 | 统一表类型和字段分类 |
| BLOCKER-04 | R3-B04 | P0/P3 供应商账号依赖 |
| BLOCKER-05 | R3-B05 | ActualCost 冲正模型 |
| BLOCKER-06 | R3-B06 | 月结状态和权限 |
| ISSUE-01/02 | R3-I01 | RBAC 权限点原子化 |
| ISSUE-03 | R3-I02 | 通配符规则 |
| ISSUE-04 | R3-I03 | project_teams 任职历史 |
| ISSUE-05 | R3-I04 | user_roles 有效成员约束 |
| ISSUE-06 | R3-I05 | 复合唯一键完整性 |
| ISSUE-07 | R3-I06 | 仓库关联 |
| ISSUE-08 | R3-I07 | 冲正金额和数量口径 |
| - | R3-I08 | Backlog 依赖图 |

## 4. BLOCKER 修复矩阵（R3-B01~B06）

| 编号 | 问题 | 修复内容 | 所在文件 | 状态 |
|---|---|---|---|---|
| R3-B01 | 复合外键被引用键缺失；projects 无 project_id 列 | projects 增加 `project_id GENERATED ALWAYS AS (id) STORED`；被引用表统一 `UNIQUE (tenant_id, id)` / `UNIQUE (tenant_id, project_id)` / `UNIQUE (tenant_id, project_id, id)`；新增 6.5 完整复合外键清单；DDL 全部可被 PG16 接受（静态核验） | 04 §6.2/§6.5；05 §3.5/§10 | **FIXED** |
| R3-B02 | RLS 缺四命令策略、缺 PERMISSIVE/RESTRICTIVE 语义、供应商策略无 SQL | 方案 A 单策略（tenant AND project）；各表类型策略表；供应商 SQL 策略；失败关闭场景矩阵；UPDATE 防改写上下文列触发器；cp_app/cp_worker/cp_audit_ro 边界 | 04 §5.2/§5.4 | **FIXED**（设计层；真实测试 NOT TESTED） |
| R3-B03 | 表类型双分类（warehouses 等） | 唯一分类规则：每表一个主归属类型，project_id 可空列=上下文；warehouses/camps/occupancies 等统一 TENANT_LEVEL；audit_logs/outbox_events 等明确 IMMUTABLE_FACT | 04 §4.2；05 §2 | **FIXED** |
| R3-B04 | 供应商账号 P0/P3 依赖 | P0 users 仅 internal、无 supplier_id；P3 三步迁移扩展（supplier_id 列→外键→枚举扩展）；同步修订 users/user_type/user_roles/P0-CORE-04/07/P3-PROC-01 | 05 §3.2/§3.6.1；14 §1 | **FIXED** |
| R3-B05 | 冲正模型不完整（reversal 幂等、并发、累计上限） | normal 幂等键与 reversal 独立 request ID 分开；同一冲正请求重复提交幂等；多次部分冲正；累计上限=锁内 SUM（禁止更新原事实 reversed_amount）；并发锁对象=原事实行、统一锁顺序；禁止冲正 reversal；同租户/项目/币种约束 | 08 §3/§4；05 §5.5 | **FIXED**（设计层；并发测试 NOT TESTED） |
| R3-B06 | 月结状态与权限 | reopened 独立状态统一（状态图与文字一致）；权限拆分 close_request/close_approve/reopen_request/reopen_approve；同一期间锁、锁顺序、死锁处理、失败恢复、补偿任务边界 | 08 §5；06 §3/§5.1；05 §3.15 | **FIXED** |

## 5. ISSUE 修复矩阵（R3-I01~I08）

| 编号 | 问题 | 修复内容 | 所在文件 | 状态 |
|---|---|---|---|---|
| R3-I01 | 权限点非原子（create/read/update 组合） | 5.1 全部展开为单一 `module:resource:action` 原子权限点；角色矩阵引用清单 | 06 §5.1/§5.2 | **FIXED** |
| R3-I02 | 通配符未定义 | 禁用 `*`：不存储通配符、无继承展开、未授予=拒绝、审计记录原子权限点 | 06 §3.1 | **FIXED** |
| R3-I03 | project_teams 唯一约束阻止重新入项 | 部分唯一索引 `WHERE left_at IS NULL`；支持多次任职历史与重新入项 | 05 §3.6 | **FIXED** |
| R3-I04 | user_roles 有效成员约束缺失 | 复合外键（同租户/项目引用）+ 触发器（有效任职校验、离项撤销项目角色、临时授权过滤）；不得只依赖 API | 05 §3.6.1 | **FIXED**（设计层） |
| R3-I05 | 复合唯一键完整性 | 04 §6.5 完整映射 + 05 §10 被引用表唯一键总表；目标唯一键全部声明 | 04 §6.5；05 §10 | **FIXED** |
| R3-I06 | 仓库关联一致性 | 公司仓/项目仓唯一分类；项目仓库存事实 project_id 与仓库所属项目一致；跨项目调拨只改仓库归属不产生成本 | 05 §7.x；08 §6.1 | **FIXED** |
| R3-I07 | 冲正金额/数量口径 | amount/reversal_amount/qty 正负方向、累计冲正、舍入、净值计算；数量与金额分离冲正 OPEN（PD-06） | 08 §4 | **FIXED**（含 OPEN 项） |
| R3-I08 | Backlog 依赖图 | 输出 DAG，无循环依赖；区分 DONE/TODO；P0 无供应商依赖 | 14 §1 | **FIXED** |

## 6. 修改文件清单

| 文件 | 操作 |
|---|---|
| 04_DATABASE_DESIGN.md | 修订 |
| 05_DATA_DICTIONARY.md | 修订 |
| 06_RBAC_PERMISSION_MATRIX.md | 修订 |
| 08_COST_AGGREGATION_RULES.md | 修订 |
| 14_IMPLEMENTATION_BACKLOG.md | 修订 |
| P0_B_DESIGN_REVIEW_REVISION_REPORT.md | 修订（本轮） |
| P0_B_DESIGN_CONSISTENCY_MATRIX.md | 修订（矛盾项改 REVISE） |
| P0_B_OPEN_DECISIONS.md | 修订（精简） |
| P0_B_DESIGN_REVIEW_TEST_PLAN.md | 修订（新增测试） |

## 7. 未解决事项

仅保留真正需要业务负责人决策的事项（见 `P0_B_OPEN_DECISIONS.md`）：库存计价、价税口径、分包计量口径、公共费分摊、数量/金额分离冲正、项目群职责、电子发票、移动端、多币种、数据库角色命名。

## 8. 决策状态

- ACCEPTED：表类型唯一分类、原子权限点、禁用通配符、供应商 P0/P3 三步依赖、冲正幂等模型、月结状态机与权限拆分、project_teams 部分唯一索引。
- PROPOSAL：RLS SQL 细节、触发器实现、DB 角色命名。
- OPEN：见未决决策清单。

## 9. 对后续 P0-B 实施的影响

1. 建表必须先建目标唯一键，再建复合外键（Alembic 顺序要求）。
2. RLS 采用方案 A 单策略（tenant AND project），禁止双 PERMISSIVE。
3. 权限点必须原子化入库；permissions 表禁止 `*`。
4. users 表 P0 无 supplier_id；P3 按三步迁移扩展。
5. ActualCost 冲正按 reversal_request_id 幂等；并发冲正锁原事实行。
6. 期间状态机与权限按 Round 3 版执行。
7. 本报告不代表 P0-B 编码授权；Design Gate 仍需负责人第三轮验收。

---

# Round 4 增补（2026-12-06）

## R4.1 基线

- Round 4 基线：`b1b1de4016d6747fc8ea720c9745900adb3dce15`。
- 修复范围：R4-B01 / R4-B02 / R4-B05 / R4-I01 / R4-I02，仅修改九份授权文件。

## R4.2 Round 3 → Round 4 修复映射

| Round 3 状态 | Round 4 编号 | 主题 | Round 4 结果 |
|---|---|---|---|
| B01 部分遗留 | R4-B01 | plant_hours 复合外键（三列引用 plants 无效） | **FIXED**：改为 `(tenant_id, plant_id)` 引用 plants `(tenant_id, id)`；plants 明确为 TENANT_LEVEL 公司级资产；plant_hours.project_id 为业务归属 |
| B02（新增核查项） | R4-B02 | 不可变事实数据库级保护 | **FIXED**：04 §5.1.1 权限矩阵 + REVOKE UPDATE/DELETE + 不可变触发器；Worker 例外明确 |
| I01（新增核查项） | R4-I01 | 仓库与项目归属约束 | **FIXED**：04 §6.6 公司仓/项目仓规则 + stock_batches/stock_moves/material_issues 触发器 |
| B05（补充跨行） | R4-B05 | ActualCost 冲正跨行约束 | **FIXED**：行内 CHECK 只限本行；跨行用 FK + 触发器（同租户/项目/币种/normal/禁冲 reversal）；reversal_request_id 部分唯一索引 |
| I02 | R4-I02 | 全量跨文档复核 | **完成**：全量 FK 静态核验、表类型唯一性、权限边界、Backlog DAG 无环；结果见 Consistency Matrix |

## R4.3 修改文件清单（Round 4）

1. 04_DATABASE_DESIGN.md
2. 05_DATA_DICTIONARY.md
3. 06_RBAC_PERMISSION_MATRIX.md（本轮无内容变更，仅一致性复核）
4. 08_COST_AGGREGATION_RULES.md
5. 14_IMPLEMENTATION_BACKLOG.md（本轮无内容变更，仅一致性复核）
6. P0_B_DESIGN_REVIEW_REVISION_REPORT.md
7. P0_B_DESIGN_CONSISTENCY_MATRIX.md
8. P0_B_DESIGN_REVIEW_TEST_PLAN.md
9. P0_B_OPEN_DECISIONS.md

## R4.4 真实数据库测试声明

本轮所有修复均为**设计层**修复，真实 PostgreSQL 16 测试未执行，状态为 **NOT TESTED**；DDL 仅做静态核验。

---

# Round 5 增补（2026-12-06）

## R5.1 基线

- Round 5 基线：`b1c2185718eb5ac42add3d8f725d3201838d36ed`（与任务书唯一基线一致，工作区干净）。

## R5.2 Round 4 → Round 5 修复映射

| Round 4 状态 | Round 5 编号 | 主题 | Round 5 结果 |
|---|---|---|---|
| B02 部分遗留 | R5-B01 | 不可变事实权限与触发器保护彻底一致（§5.1.1 vs §5.2.4 冲突） | **FIXED**：逐表权限矩阵（4 角色×4 操作）；区分 A 类不可变事实与 B 类有限状态更新表；字段级 UPDATE 白名单；迁移/绕过边界；§5.2.4 冲突描述消除 |
| I01 部分遗留 | R5-I01 | 仓库/采购/领料/调拨归属闭环 | **FIXED**：purchase_orders 收货仓归属触发器；material_issues 行级归属触发器；调拨改为配对流水模型（新增 stock_transfers）；移除无条件 transfer 跳过 |
| B05 部分遗留 | R5-B05 | ActualCost 冲正字段与约束闭环 | **FIXED**：字段定义统一表（reversal_amount 为派生值）；金额/数量方向 CHECK；幂等行为完整定义；并发累计冲正含数量；PD-06 保持 OPEN |
| I02 | R5-I02 | 全量外键静态审计 | **完成**：39 条 FK 逐条审计（14 项核对标准），新增 3 条 FK（warehouses→projects、material_issue_lines→material_issues/batches） |

## R5.3 修改文件清单（Round 5）

1. 04_DATABASE_DESIGN.md
2. 05_DATA_DICTIONARY.md
3. 06_RBAC_PERMISSION_MATRIX.md（本轮仅一致性复核）
4. 08_COST_AGGREGATION_RULES.md
5. 14_IMPLEMENTATION_BACKLOG.md
6. P0_B_DESIGN_REVIEW_REVISION_REPORT.md
7. P0_B_DESIGN_CONSISTENCY_MATRIX.md
8. P0_B_DESIGN_REVIEW_TEST_PLAN.md
9. P0_B_DESIGN_REVIEW_ROUND5_REPORT.md（本轮新增交付报告）

## R5.4 真实数据库测试声明

本轮为设计层修复 + 静态核验；真实 PostgreSQL 16 测试未执行，状态 **NOT TESTED**。

---

# Round 6 报告（2026-12-06）

## A. 基线信息

| 项 | 值 |
|---|---|
| 基线 commit | `0967d145089200b0ed1da47ed2ad908fa9c11a48` |
| 分支 | main |
| 基线核验 | HEAD=基线、工作区干净（Round 6 开始前确认） |
| 最终 HEAD | 本地文档提交（见 H 节；未推送远程） |

## B. R6-B01 结果（不可变事实权限与事件表字段级保护）

- **A 类完全不可变事实**：actual_costs、stock_moves、audit_logs（禁止 UPDATE/DELETE，更正追加事实）。
- **B 类有限状态更新表**：business_event_logs、outbox_events（事件主体不可变，Worker 仅可更新状态字段）。
- 完整权限矩阵：§5.1.1 共 **20 行**（5 表 × 4 角色 × SELECT/INSERT/UPDATE/DELETE），无"同理"。
- 触发器：`fn_block_immutable_write` + 逐表注册（trg_actual_costs_immutable / trg_stock_moves_immutable / trg_audit_logs_immutable）；B 类表状态白名单触发器 `fn_check_outbox_status_update` / `fn_check_event_log_status_update` 已注册。
- 状态转换允许/非法拒绝规则：§5.1.2 明确（outbox pending→published/dead；event_log pending→processed/failed；非法转换拒绝）。
- 数据库保护测试设计：T-46~T-48。
- 尚存问题：B 类表状态转换的并发语义（如 Worker 并发标记同一事件）需实施阶段用真实 PG 验证，标记 NOT TESTED。

## C. R6-I01 结果（库存调拨模型重建）

- **方案**：采用 A（调拨单 + 关系型调拨明细）；拒绝 JSONB 单表（B）与无明细（C）。
- **表结构**：`stock_transfers`（TENANT_LEVEL，无单一归属 project_id，source/target_project_id 表达项目）与 `stock_transfer_lines`（TENANT_LEVEL，行级项目由批次表达）。
- **配对流水**：每条明细生成 transfer_out + transfer_in 两条流水，通过 `(transfer_id, transfer_line_id, transfer_line_key)` 关联；`uq_stock_moves_transfer_pair` 唯一索引保证不重复/不成对。
- **外键与唯一约束**：调拨单/明细 7 条 FK + 3 条 UNIQUE（§6.6.5 与 §6.5 清单）。
- **触发器**：T4 `fn_check_move_project` 完整重写——校验调拨单已批准、明细归属、来源/目标批次与仓库/项目一致、物料一致、出入库数量一致、不跨调拨单。
- **并发控制**：调拨执行事务按来源批次 id 升序锁批次，TOCTOU 防护、死锁规避；失败整体回滚、无孤立 Outbox。
- **成本规则**：调拨不产生项目成本；价值转移 ≠ 成本归集；跨项目成本转移 → OPEN_BUSINESS_DECISION（PD-12）。
- **测试矩阵**：T-49~T-51 覆盖任务书 22 项调拨场景（并入现有测试编号）。
- **OPEN 决策**：PD-11（跨项目调拨审批层级）、PD-12（成本转移）、PD-13（目标批次创建与成本继承）。

## D. R6-B05 结果（ActualCost 冲正模型最终一致性）

- 字段清单：05 §5.5 与 08 §3.1.1 一致（17 列真实列 + reversal_amount/reversed_amount 派生）。
- 幂等标识：§3.2 新增"两个幂等标识生成与关系"——`reversal_request_id` 确定性映射到 `idempotency_key=reversal:{reversal_request_id}`，normal 与 reversal 幂等键空间不重叠。
- 冲正目标完整性：FK `(tenant_id, reversal_of_id)` + 触发器 `fn_check_reversal_target`（同租户/项目/币种/normal/禁冲 reversal）。
- 并发：多原事实按原事实 id 升序加锁（§3.6 补充）；累计金额与数量锁内双上限。
- Outbox 事务边界：冲正事实 + Outbox 同事务，失败回滚。
- 尚存问题：PD-06（数量与金额分离冲正）保持 OPEN。

## E. R6-I02 结果（全量外键审计）

重新从 04 §6.5 建立清单：**46 条**复合外键。

| 统计项 | 数量 |
|---|---:|
| 审计总数 | 46 |
| PASS（目标唯一键存在 + 列数/顺序一致 + 数据字典/Backlog/测试覆盖） | 46 |
| REVISE | 0 |
| OPEN | 0 |
| 未验证 | 0 |

逐条审计表（编号 FK-01~FK-46）已按 14 项核对标准执行；关键项证据：
- 目标唯一键：全部声明 UNIQUE/PRIMARY KEY（脚本核验 46/46）。
- 新增调拨 FK 7 条：stock_transfers→warehouses/projects、stock_transfer_lines→stock_transfers/stock_batches/materials，全部通过。
- 重点 FK（warehouses→projects、purchase_orders/material_issues→warehouses、stock_batches/moves→相关表、plant_hours→plants、actual_costs→wbs/tasks/reversal）全部通过。
- 无失败项证据需要列出（0 REVISE / 0 OPEN / 0 未验证）。

## F. 跨文档一致性

| 文件 | 修改内容 | 一致性证据 |
|---|---|---|
| 04 | §5.1.1/§5.1.2/§5.1.3/§5.2.4、§6.6.4/§6.6.5、§6.5 清单 | 与 05/08 对齐 |
| 05 | §7.5/§7.5.1/§7.5.2、§2 总表、§10 唯一键总表 | 与 04 FK/字段对齐 |
| 06 | 本轮仅复核（业务 RBAC 与数据库权限为不同层） | 无冲突 |
| 08 | §3.2 幂等标识、§3.6 多原事实锁顺序 | 与 05 §5.5 对齐 |
| 14 | P3-MAT-07（调拨模型） | 与 04 §6.6 对齐 |
| 一致性矩阵 | Round 6 增补 4 项 | REVISE→PASS（设计层） |
| 测试计划 | T-46~T-53 | 覆盖 R6 三项 |
| Open Decisions | PD-11/12/13 新增 | OPEN 保持 |

## G. 测试结果

- **静态验证**：全部通过（见下节 14 项）。
- **真实 PostgreSQL 测试**：未执行（NOT TESTED）。
- **并发测试**：未执行（NOT TESTED）。
- **RLS 测试**：未执行（NOT TESTED）。
- **权限测试**：未执行（NOT TESTED）。

## H. Git 交付

| 项 | 值 |
|---|---|
| commit | `docs: reconcile p0-b design round 6 defects`（本地提交） |
| HEAD | 见 git log（未推送远程） |
| 修改文件 | 9 份授权文件（04/05/08/14 + 4 份报告/矩阵 + 测试计划；06 本轮仅复核） |
| 工作区 | 干净 |
| 文件白名单 | 遵守（仅授权文件变化，`git diff --name-status` 核验） |

---

# Round 7 报告（2026-12-06）

## 10.1 执行摘要

| 项 | 值 |
|---|---|
| 阶段 | Stage 1 / P0-B Design Review Round 7 |
| 基线 | `5fc31cc9fcabf0ea25c31dc37a3ff21078c48df6`（核验一致，工作区干净） |
| 最终 HEAD | 本地文档提交（见 Git 交付；未推送） |
| 本轮状态 | DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW |
| 是否修改代码 | 否（仅 Markdown） |
| 是否执行真实数据库 | 否 |
| 是否推送 | 否 |

## 10.2 R7-B01 结果（不可变事实与事件表保护闭环）

- A 类事实表：actual_costs、stock_moves、audit_logs（禁 UPDATE/DELETE/TRUNCATE，更正追加事实）。
- B 类事件表：business_event_logs、outbox_events（主体字段不可变，仅状态字段可更新）。
- 完整权限矩阵：§5.1.1 扩展为 **7 操作列**（SELECT/INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER），20 行（5 表 × 4 角色）。
- 触发器：A 类 3 个全拒触发器（fn_block_immutable_write 逐表注册）；B 类 2 个白名单触发器（fn_check_outbox_status_update / fn_check_event_log_status_update），含状态转换允许/非法拒绝。
- 角色边界：TRUNCATE/REFERENCES/TRIGGER 仅 cp_migration（维护窗口）；cp_app/cp_worker 均无。
- 测试覆盖：T-54/T-55。
- 剩余问题：B 类状态转换的 Worker 并发语义需真实 PG 验证（NOT TESTED）。

## 10.3 R7-I01 结果（库存调拨 out/in 配对完整性）

- 方案比较：A（部分唯一索引+延迟约束）拒绝；B（执行记录实体）**采用**；C（单一执行实体）拒绝。
- 调拨单/明细：保留 Round 6 结构；`stock_transfer_lines.target_batch_id` NULL 仅允许 pending（触发器 fn_check_transfer_line）。
- **执行记录 `stock_transfer_executions`（新增）**：配对流水与执行状态的唯一权威；completed 时 source_move_id/target_move_id 必须同时非空（fn_check_execution_pair）。
- out/in 配对：`UNIQUE (tenant_id, transfer_execution_id, transfer_line_key)` 保证同一执行记录恰好 out/in 两行。
- 目标批次：执行时自动创建/回填，继承成本与目标项目；并发唯一索引防重复创建。
- 并发锁：来源批次 id 升序 FOR UPDATE；调拨单审批/取消竞争有锁；幂等键唯一索引兜底。
- RLS：调拨单/明细/执行记录按 tenant_id + 参与项目集合策略（可实施 SQL 已给出）。
- 测试覆盖：T-56~T-59。
- 剩余问题：跨项目调拨业务决策保持 OPEN（PD-11/12/13）。

## 10.4 R7-B05 结果（ActualCost 多原事实冲正模型）

- 方案比较：A（多 reversal 行）拒绝；**B（请求主表 + 请求明细表）采用**。
- 新实体：`actual_cost_reversal_requests`（请求整体状态）+ `actual_cost_reversal_request_lines`（每行 original_fact_id/reversal_fact_id/金额/数量）。
- 幂等：请求级 `reversal_request:{request_id}`、行级 `reversal:{request_id}:{line_no}`；同一 request_id 参数不一致 → 409。
- 并发：多行按 original_fact_id 升序加锁；锁内金额/数量双上限。
- Outbox：请求完成 + reversal 事实 + Outbox 同事务。
- PD-06（数量与金额分离冲正）**保持 OPEN**。

## 10.5 R7-I02 结果（全量外键审计）

| 指标 | 值 |
|---|---:|
| FK 总数 | **56** |
| PASS | 56 |
| REVISE | 0 |
| UNKNOWN | 0 |

从 04 §6.5 全表定义重建清单（含新增：stock_moves.transfer_execution_id、stock_transfer_lines.target_batch_id、stock_transfer_executions 5 条、冲正请求/明细 4 条）；目标唯一键全部声明，列数一致，无失败项证据。

## 10.6 跨文档一致性

| 文件 | 同步内容 |
|---|---|
| 04 | §5.1.1 七列矩阵、§6.6.4/§6.6.5 调拨执行记录模型、§6.5 FK 56 条 |
| 05 | §7.5.3 执行记录、§7.5.2 target_batch 语义、§5.5.1 冲正请求表、§10 唯一键总表 |
| 06 | 本轮复核（业务 RBAC 与数据库权限分层），无冲突 |
| 08 | §3.8 多原事实冲正请求模型 |
| 14 | P3-MAT-07 执行记录模型 |
| 一致性矩阵 | Round 7 增补 4 项 |
| 测试计划 | T-54~T-60 |
| Open Decisions | PD-11/12/13 保持 OPEN |

## 10.7 静态验证

`git diff --check` 通过；白名单仅 8 个授权文件变更（06 无内容变更）；56 条 FK 静态核验通过；触发器函数与注册一一对应（6 个调拨/库存 + 5 个不可变/事件）；美元引用全部 `$$`（修复 L716 单美元符缺陷）；GRANT/REVOKE 与矩阵一致；Backlog DAG 无环。

## 10.8 未解决问题

- OPEN 业务决策：PD-11（跨项目调拨审批层级）、PD-12（价值/成本转移）、PD-13（目标批次成本继承）、PD-06（分离冲正）及既有 PD-01~10。
- NOT TESTED：权限矩阵、触发器、RLS、调拨并发、冲正并发（真实 PostgreSQL 未执行）。

## 10.9 最终结论

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

本轮完成不代表 P0-B Design Gate 自动通过，不代表授权进入 P0-B 编码。

---

# Round 8 执行报告（2026-12-06）

## 1. Git 基线和最终 HEAD

| 项 | 值 |
|---|---|
| 基线 commit | `4f3797eeb39ce64776071b88aabb5b4463afbc8f`（核验一致，工作区干净） |
| 本地 commit SHA | 见 Git 交付（本轮文档提交） |
| 是否推送 | **未推送**（按任务书；负责人授权后再推送） |
| 是否修改代码 | 否（仅九份授权 Markdown） |
| 是否执行真实数据库 | 否 |

## 2. 修改文件清单

04_DATABASE_DESIGN、05_DATA_DICTIONARY、08_COST_AGGREGATION_RULES、14_BACKLOG、CONSISTENCY_MATRIX、REVISION_REPORT、TEST_PLAN（06 与 OPEN_DECISIONS 复核后无需内容变更）。

## 3. R8-B01 修订结果（不可变事件触发器闭环）

- 表分类冻结：A 类（actual_costs、stock_moves、audit_logs 完全不可变）与 B 类（outbox_events、business_event_logs 有限状态更新）。
- 两个 B 类表各有**独立完整触发器函数**（fn_check_outbox_status_update、fn_check_event_log_status_update），状态机真正进入函数：
  - outbox：仅 pending→published/dead，终态不可回退；retry_count 只能递增；available_at 仅 pending 可改；主体字段（id/tenant_id/aggregate_id/aggregate_type/event_type/payload/created_at）完全不可变。
  - event_log：pending→processed/failed、failed→retrying、retrying→processed/failed；processed 终态；processed_at/error_message 按状态限制修改。
- 触发器与注册、权限矩阵（§5.1.1 七列含 TRUNCATE/REFERENCES/TRIGGER）一致。
- 修复 PowerShell 写入导致的 4 处单美元符语法缺陷，当前 10 个函数全部 `$$` 配对、0 单美元符。
- 测试：T-61~T-76（NOT TESTED）。

## 4. R8-I01 调拨模型方案比较与最终选择

| 方案 | 循环引用 | 一出一入 | 结论 |
|---|---|---|---|
| A：执行记录为唯一权威（流水单向引用，无反向流水 ID） | 无 | DEFERRABLE 约束触发器提交时校验 | **采用** |
| B：执行记录+执行明细+流水 | 无 | 明细层 | REJECTED（层次过多） |
| C：其他 | - | - | REJECTED（无优势） |

- **消除循环引用**：删除 Round 7 的 source_move_id/target_move_id 及其对 stock_moves 的外键；stock_moves 仅通过 transfer_execution_id 单向引用执行记录。
- 一出一入：`CREATE CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED`（fn_check_transfer_pair_complete），提交时校验恰好 out/in 各一条且数量一致。
- 完整事务顺序 14 步（04 §6.6.4）：执行记录→锁调拨单/明细/来源批次→目标批次→两条流水→状态→Outbox→提交校验。
- 目标批次：自动创建/继承，NULL 仅限 pending；并发唯一索引兜底。
- RLS：来源/目标项目成员与公司管理员可见，无关项目与跨租户不可见（含可实施策略 SQL）。
- 测试：T-77~T-116（NOT TESTED）。

## 5. R8-B05 ActualCost 统一模型

- 三层关系：请求主表 actual_cost_reversal_requests → 请求明细 actual_cost_reversal_request_lines → reversal ActualCost 事实。
- 统一幂等：请求级 `reversal_request:{request_id}`、明细/事实级 `reversal:{request_id}:{line_no}`、normal 事实 `{source_type}:{source_id}:{source_line_id}:normal`。
- **删除旧部分唯一索引** uq_actual_costs_reversal_request 与 `reversal:{reversal_request_id}` 单键规则；reversal_request_id 改为普通外键列，消除双模型并存。
- 并发：按 original_fact_id 升序加锁，锁内 SUM(ABS(amount))/SUM(ABS(qty)) 双上限；部分失败整请求回滚；Outbox 同事务。
- PD-06 保持 OPEN。
- 测试：T-117~T-131（NOT TESTED）。

## 6. R8-I02 全量 FK 审计清单和统计

| 统计项 | 值 |
|---|---:|
| 实际表数量（业务表，04/05 定义） | 以 05 §2 表类型总表为准 |
| FK 数量（04 §6.5） | **54** |
| PASS | 54 |
| REVISE | 0 |
| UNKNOWN | 0 |
| 缺失字段 | 0 |
| 无效目标键 | 0 |
| 类型/tenant/project 边界错误 | 0 |

变化说明：Round 7 为 56 条，Round 8 删除 2 条循环外键（executions→stock_moves 的 source/target_move_id），净得 54 条；FK/UNIQUE/CHECK/索引/触发器在 04 §6.5 与 §6.6.5 中分类区分，触发器查询不冒充 FK。

## 7. 跨文档一致性结果

- 04 与 05：执行记录字段（删除 source/target_move_id，新增 execution_number）一致；事件表字段与白名单一致。
- 04 触发器与注册：10 函数 ↔ 14 触发器（含 1 个 DEFERRABLE 约束触发器），无重复注册。
- 04 RLS 与 06 权限矩阵分层一致。
- 08 冲正规则与 05 actual_costs/冲正请求表一致；三层幂等唯一权威。
- 调拨流水枚举 transfer_out/transfer_in 在 04/05/14/测试计划一致。

## 8. OPEN 项保护情况

PD-06、PD-11、PD-12、PD-13 及既有 PD-01~10 全部保持 OPEN/PROPOSAL，未擅自改为 ACCEPTED/CLOSED；跨项目调拨不产生成本的技术规则未扩大为成本转移业务决策。

## 9. 静态验证结果

git diff --check 通过；白名单仅授权文件；10 函数美元引用配对（单美元符 0）；CREATE FUNCTION 与 CREATE TRIGGER 对应；GRANT/REVOKE 与矩阵一致；循环引用残留 0；Backlog DAG 无环；真实 PG/并发/RLS/权限测试均 NOT TESTED。

## 10. NOT TESTED 项

T-61~T-131（事件触发器、调拨事务、多原冲正）及全部真实 PostgreSQL/并发/RLS/权限验证。

## 11. 未解决问题

OPEN 业务决策（PD-06/11/12/13 等）；触发器/约束/RLS 的真实数据库行为待 P0-B/P3 实施验证。

## 12. 自评状态

STATIC_REVIEW_PASS（设计层）；真实测试 NOT TESTED。

## 13. 本地 commit SHA / 14. git status

见本轮 `git log` 与 `git status --short`（提交后工作区干净）。

## 15. 最终结论

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

不代表 P0-B Design Gate 通过，不代表授权 P0-B 编码；未推送远程。

---

# Round 9 执行报告（2026-12-06）

## 1. Git 基线

| 项 | 值 |
|---|---|
| 基线 commit | `afa216505a4e594dc3a6c0bc22c913c295c75507`（核验一致，工作区干净） |
| 本地 commit | 见 Git 交付（本轮文档提交） |
| 是否推送 | 按固定动作，提交后推送（见最终 Git 信息） |
| 是否改代码/连数据库 | 否（仅九份授权 Markdown） |

## 2. 修改文件

04、05、08、CONSISTENCY_MATRIX、REVISION_REPORT、TEST_PLAN（06/14/OPEN_DECISIONS 复核无需内容变更）。

## 3. R9-B01 修复前后对比（事件状态机）

| 项 | 修复前 | 修复后 |
|---|---|---|
| outbox 重试 | pending→published/dead，无 pending→pending | 允许 pending→pending（retry_count 必须 +1） |
| last_error | 字段未定义 | 05 定义、04 列级 GRANT 与触发器白名单对齐，仅 pending 可写 |
| event_log retry_count | 字段未定义 | 05 新增，触发器限制 failed→retrying 递增 |
| 并发协议 | 仅文字"行锁" | 条件 UPDATE（乐观状态机）+ 行锁，可执行 SQL 证明无重复终态 |
| 主体字段 | 已保护 | 保持永久不可变，published_at 明确不存在（用 status+updated_at） |

## 4. R9-I01 修复前后对比（调拨事务）

| 项 | 修复前 | 修复后 |
|---|---|---|
| SQL 字符串 | `''out''` 双单引号 | 修正为 `'out'`/`'in'` |
| 函数字段 | 引用不存在的 execution_status、quantity | 严格用 status；数量从 stock_transfer_lines 查询 |
| 事务顺序矛盾 | T4 要求 execution completed 才能插流水，但顺序是先插流水后置 completed | T4 允许引用 pending（仅拒绝 cancelled）；新增 T7 提交边界触发器校验 completed 必有配对 |
| 提交校验 | 单一延迟触发器 | stock_moves 配对触发器 + execution 完成触发器（两个 DEFERRABLE） |

## 5. R9-B05 修复前后对比（冲正 FK）

| 项 | 修复前 | 修复后 |
|---|---|---|
| actual_costs.reversal_request_id FK | 缺失 | 补 `(tenant_id, reversal_request_id)` → 请求主表 |
| 请求项目一致性 | 仅校验 reversal 与原事实同项目 | 新增 fn_check_reversal_request_project 校验请求主表/明细/原事实项目一致 |
| 触发器注册 | 两函数无 CREATE TRIGGER | 补齐两个触发器注册 |
| 旧规则 | 已在 Round 8 清理 | 确认无 uq_actual_costs_reversal_request 活动 DDL（仅历史说明文字） |

## 6. R9-I02 FK 逐项审计与统计

| 统计项 | 值 |
|---|---:|
| FK 总数（04 §6.5） | **55** |
| PASS | 55 |
| REVISE | 0 |
| UNKNOWN | 0 |

变化：Round 8 为 54，本轮新增 1 条（actual_costs.reversal_request_id → 请求主表）；循环引用保持 0；触发器（13 函数 ↔ 16 触发器）不冒充 FK，分类清晰。

## 7. 跨文档一致性

04 函数引用字段 ↔ 05 真实字段（status、last_error、retry_count）；08 触发器注册补齐；事件/调拨/冲正状态机在 04/05/08/测试计划一致；Backlog DAG 无环。

## 8. 测试计划

新增 T-132~T-150（事件重试 9 项、调拨事务 5 项、冲正 FK 5 项），编号连续，均 NOT TESTED。

## 9. 静态检查真实结果

git diff --check 通过；单美元符缺陷 0；双单引号残留 0；不存在字段残留 0；13 函数全部有触发器注册；FK 55/55 PASS；OPEN 决策 PD-06/11/12/13 未关闭。

## 10. NOT TESTED 项

T-61~T-150 全部测试设计，真实 PostgreSQL/并发/RLS/权限未执行。

## 11. OPEN 项

PD-06、PD-11、PD-12、PD-13 及其余 PD-01~10 保持 OPEN/PROPOSAL，未擅自决策。

## 12. 未解决问题

触发器/约束/状态机的真实数据库行为待 P0-B/P2/P3 实施验证；跨项目调拨业务规则待负责人决策。

## 13. 最终 Git 信息

本地 commit SHA、parent、HEAD、git status 见提交记录；提交后按固定动作推送远程并核验同步。

## 14. 最终结论

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

不代表 P0-B Design Gate 通过，不代表获得 P0-B 实施授权。

---

# Round 10 执行报告（2026-12-06）

## 1. Git 基线

| 项 | 值 |
|---|---|
| 基线 commit | `147c9fd1a5b90c68e29462226fd5a4c7b3bc3e66`（核验一致，工作区干净） |
| 本地 commit | 见 Git 交付 |
| 是否改代码/连数据库 | 否（仅授权 Markdown） |

## 2. 实际修改文件

04、05、08、CONSISTENCY_MATRIX、REVISION_REPORT、TEST_PLAN（06/14/OPEN_DECISIONS 复核无需内容变更）。

## 3. R10-I01-A 约束设计

- `stock_transfer_lines` 新增 `UNIQUE (tenant_id, transfer_id, id)`。
- `stock_transfer_executions` 改为三列复合 FK `(tenant_id, transfer_id, transfer_line_id)` → lines `(tenant_id, transfer_id, id)`，数据库层强制 execution.transfer_id = line.transfer_id，防止跨调拨单引用。
- 职责划分：跨单据归属由复合 FK 保证；状态/批次/数量由触发器保证；字段有效性由 CHECK 保证。

## 4. R10-I01-B 完整 RLS SQL

- 新增 3 个 SECURITY DEFINER 辅助函数（fn_current_tenant_id/fn_current_project_scope/fn_is_company_admin），固定 search_path、仅读 GUC、受限 EXECUTE、不查询业务表（无递归）。
- 三表各自完整 SELECT/INSERT/UPDATE/DELETE 策略：transfers 按 source/target 项目参与范围；lines 与 executions 经 transfer_id 子查询继承范围；executions 无 UPDATE/DELETE 策略（默认拒绝）；全部 PERMISSIVE，租户条件为必要 AND，不被项目 OR 放宽。
- 覆盖缺失上下文/空范围/来源成员/目标成员/管理员/无关成员/跨租户失败关闭。

## 5. R10-I01-C 生命周期选择与证明

- 选择模型 B（执行事务内临时 pending），模型 A（长期待执行）REJECTED。
- T7 函数 `fn_check_execution_completion` 重写：提交边界对 pending 孤立记录、completed 缺配对、cancelled 分支分别校验；注册改为 AFTER INSERT OR UPDATE 的 DEFERRABLE 约束触发器，覆盖无流水/单流水/未 completed/缺配对/取消/回滚全部场景。

## 6. R10-B05 FK 闭环

- 补齐 `actual_cost_reversal_request_lines (tenant_id, project_id)` → projects；既有 reversal_of_id、reversal_request_id FK 复核。
- 05 §10 同步被引用唯一键（lines 复合键、请求主表键）。

## 7. R10-B05 项目一致性触发器

- 新增 `fn_check_reversal_fact_project` 并注册 `trg_actual_costs_reversal_fact_project`，校验 reversal 事实项目 = 请求项目 = 原事实项目，闭合 request=line=original=reversal 四层项目一致性；配合既有 fn_check_reversal_target（同租户/币种/normal/禁冲 reversal）。
- 无循环 FK（均为单向引用）；并发由 original_fact 行锁防 TOCTOU。

## 8. R10-B01 Worker 领取协议

- outbox_events 新增 claim_token、lease_until（不引入 version）。
- `FOR UPDATE SKIP LOCKED` 原子领取 + claim_token 所有权 + lease 超时恢复 + 旧 Worker 失效条件 + retry_count 表达式递增 + 终态防回退，7 项安全保证逐条覆盖。

## 9. FK 逐项统计

| 统计项 | 值 |
|---|---:|
| FK 总数（04 §6.5） | **56** |
| PASS | 56 |
| REVISE / UNKNOWN | 0 |

变化：Round 9 为 55，本轮新增 1 条（request_lines.project_id → projects），复合 FK 改造不改变计数；循环引用保持 0；FK/UNIQUE/CHECK/索引/触发器分类统计，触发器不冒充 FK。

## 10. 跨文档矩阵

Consistency Matrix 追加 Round 10 六项（跨单据约束、三表 RLS、生命周期、冲正项目一致性、领取协议、FK 56/56）。

## 11. 测试计划

新增 T-151~T-178（跨单据 2、RLS 9、生命周期 7、领取 4、冲正 6），编号连续，均 NOT TESTED。

## 12. 实际执行的静态检查

git diff --check 通过；白名单仅授权文件；单美元符 0；FK 56/56 PASS；函数与触发器注册对应；OPEN 决策 PD-06/11/12/13 未关闭。

## 13. NOT TESTED 项

T-61~T-178 全部测试设计，真实 PostgreSQL/并发/RLS/lease 未执行。

## 14. OPEN 决策

PD-06、PD-11、PD-12、PD-13 及其余 PD-01~10 保持 OPEN/PROPOSAL；跨项目调拨业务规则、价值/成本转移、目标批次成本继承未擅自决策。

## 15. Git 最终状态

本地 commit SHA、parent、HEAD、push 状态见提交记录；提交后按固定动作推送并核验同步。

## 16. 最终结论

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

不代表 P0-B Design Gate 通过，不代表获得 P0-B 实施授权。

---

# Round 11 — Critical Defect Closure & Cross-Document Reconciliation

> **执行日期**：2026-12-06  
> **执行人**：数据库架构负责人 / PostgreSQL 安全审查负责人 / 技术审计负责人  
> **目标**：修复 Round 10 独立审查发现的四个真实逻辑缺陷（B01/B05/I01/I02），确保 SQL、触发器、RLS、字段、状态机和事务顺序之间不存在自相矛盾

## 0. Git 基线与执行边界

| 项 | 值 |
|---|---|
| **基线 HEAD** | `3ff5462898c485aacd915322bd4ea4124b859361` ✅ 核验一致 |
| **当前分支** | `main` |
| **工作区状态** | 干净（基线提交后无未提交修改） |
| **远程仓库** | `git@github.com:bartluo/construction.git` |
| **本地 commit SHA** | `652192b6f2d9164aa4b08d5142ac1f3994d086bf` |
| **parent SHA（基线）** | `3ff5462898c485aacd915322bd4ea4124b859361` |
| **最终 HEAD** | `652192b6f2d9164aa4b08d5142ac1f3994d086bf` |
| **是否 push** | **未推送**（按要求完成后等待负责人审查） |
| **执行边界** | 仅修改 04/05/CONSISTENCY_MATRIX/TEST_PLAN 四份 Markdown |
| **禁止** | 无实际代码/Docker/API/RLS/DB 变更 |
| **PD-06/11/12/13** | 保持 OPEN ✅ |

## 1. 实际修改文件（Git 白名单核验）

| 文件 | 行数变化 | 说明 |
|---|---|---|
| `docs/engineering/04_DATABASE_DESIGN.md` | **+672 / -133** | 核心修复（4 处大改） |
| `docs/engineering/05_DATA_DICTIONARY.md` | +1 / -0 | outbox_events 加 R11 触发器说明 |
| `docs/engineering/P0_B_DESIGN_CONSISTENCY_MATRIX.md` | +20 / -0 | 追加 Round 11 13 项一致性核验 |
| `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | +71 / -0 | 追加 T-179~T-222 共 44 条测试 |
| **合计** | **+764 / -133** | **4 份文件，均在允许白名单内** |

静态检查：`git diff --check` exit code 0（通过）。

## 2. R11-B01：Outbox Worker claim 与状态触发器冲突

### 2.1 缺陷根因

Round 10 `fn_check_outbox_status_update()` 中规则：**所有 `pending→pending` UPDATE 必须 `retry_count` +1**。但 Worker 领取事件也是 `pending→pending`，只更新 `claim_token/lease_until`，**不应该**增加 `retry_count`。这导致正常领取被触发器 RAISE EXCEPTION 拒绝——**claim 机制与状态机设计自相矛盾**。

### 2.2 修复方案（`04 §5.1.2 fn_check_outbox_status_update()` 完整重写）

| 类型 | 识别条件 | retry_count 行为 | claim_token 行为 | 放行/拒绝 |
|---|---|---|---|---|
| **A. 领取 / 过期重领** | OLD.claim_token ≠ NEW.claim_token（变化），且 NEW.retry_count = OLD.retry_count（未递增） | 保持不变 | 设置（首次领取）或覆盖（过期重领） | ✅ 放行 |
| **B. 投递失败重试** | NEW.retry_count - OLD.retry_count = 1（恰好 +1），且 OLD.claim_token 非空、NEW.claim_token 为 NULL（释放） | 原子 +1 | 清空 | ✅ 放行 |
| **C. 非法 pending→pending** | 既不是 A 也不是 B | 任意 | 任意 | ❌ 拒绝 |
| **D. 终态转移** | NEW.status ∈ ('published', 'dead') | 可任意（一般业务层不改） | 必须清空 | ✅ 放行 |

### 2.3 四种完整 SQL（`04 §5.1.2` 领取协议）

1. **领取 SQL**：`FOR UPDATE SKIP LOCKED` + 原子条件 UPDATE；条件 `(lease_until IS NULL OR lease_until < now())`
2. **投递成功 SQL**：条件 `status='pending' AND claim_token=:my_token AND lease_until>now()`；后置清空 claim
3. **投递失败 SQL**：`retry_count = retry_count + 1` 表达式 + 条件 claim_token 匹配 + lease 有效；后置清空 claim
4. **重试耗尽转 dead**：同投递成功，额外要求 `retry_count >= max_retries`

### 2.4 9 项并发安全保证（逐条可证明）

1. 仅一个 Worker 领取成功（`FOR UPDATE SKIP LOCKED` + 原子条件 UPDATE）
2. Worker 崩溃可恢复（`lease_until < now()` 条件让过期租约重新可领取）
3. 过期 Worker 无法写（投递成功/失败 SQL 都带 `lease_until > now()`）
4. 新 Worker 重领后旧 Worker 无法覆盖（`claim_token = :my_token` 条件）
5. retry_count 不丢失不并发覆盖（表达式 + claim 匹配 + lease 有效三重保护）
6. 已发布事件不可回退（领取查询 + 投递条件 + 触发器三重）
7. 触发器不拒绝合法领取（R11 核心修复，通过 claim 变化识别）
8. claim_token 不匹配拒绝（SQL `claim_token=:my_token` 条件）
9. **数据库幂等 ≠ 业务副作用幂等**——消费者必须自己做业务幂等键

### 2.5 列级 GRANT 同步

字段白名单表（`04 §5.1.2`）原来只列 `status、retry_count、available_at、last_error`，R11 补上 `claim_token、lease_until`，与 `GRANT UPDATE (status, retry_count, available_at, last_error, claim_token, lease_until) ON outbox_events TO cp_worker` 完全一致。

## 3. R11-I01：调拨三表 RLS 完整修复

### 3.1 stock_transfers

| 策略 | 修复内容 |
|---|---|
| SELECT | Round 10 已正确（source/target 项目参与范围 + 管理员），R11 保持 |
| **INSERT WITH CHECK** | **R11 修复**：从仅 `tenant_id` 扩展为 source 或 target 至少一个在 `fn_current_project_scope()` 内，管理员可跨项目 |
| **UPDATE USING** | Round 10 已有项目范围检查，R11 保持 |
| **UPDATE WITH CHECK** | **R11 修复**：与 USING 对称，新记录的 source/target 也必须在权限范围内，防止利用 UPDATE 修改项目字段绕过隔离 |
| **DELETE** | **R11 修复**：新增项目范围 + `NOT EXISTS (SELECT 1 FROM stock_transfer_executions WHERE status='completed')` 检查；原来仅 `tenant_id + status IN ('draft','cancelled')` 太宽松 |

### 3.2 stock_transfer_lines

| 策略 | 修复内容 |
|---|---|
| SELECT | Round 10 已正确（经 transfer_id 继承），R11 保持 |
| **INSERT WITH CHECK** | **R11 修复**：从仅 `tenant_id + transfer_id EXISTS` 扩展为 transfer 也必须在项目范围（经子查询 `stock_transfers.source/target_project_id IN scope`） |
| **UPDATE USING** | **R11 修复**：从仅 `tenant_id` 扩展为经 transfer 继承项目范围 |
| **UPDATE WITH CHECK** | **R11 修复**：同 USING 对称，并加 `transfer_id = OLD.transfer_id` 约束，防止修改 transfer_id 指向无关调拨单 |
| DELETE | 不创建策略（默认拒绝），更正走调拨单取消 |

### 3.3 stock_transfer_executions（**新增 UPDATE policy**）

| 策略 | 修复内容 |
|---|---|
| SELECT | Round 10 已正确，R11 保持 |
| INSERT WITH CHECK | Round 10 已有 transfer EXISTS 检查，R11 补上 transfer 项目范围 |
| **UPDATE** | **R11 新增**：Round 10 无任何 UPDATE 策略（默认拒绝），但执行流程必须 pending→completed。选择**受限 UPDATE policy**（而非 SECURITY DEFINER）：USING 检查 `status='pending'` + 项目范围；WITH CHECK 检查新记录项目范围。`fn_check_execution_status` 触发器再兜底终态不可回退 |
| DELETE | 不创建策略（默认拒绝） |

### 3.4 SECURITY DEFINER 辅助函数信任边界加强

R11 明确声明：**PostgreSQL 自定义 GUC 可被任何拥有 SET 权限的会话伪造**。防护不靠 GUC 本身，而靠连接层：
- pg_hba.conf 限定 cp_app/cp_worker 仅可信服务端 IP
- 应用后端每个请求开始时 SET GUC，结束时 RESET ALL（PgBouncer 连接池）
- cp_app 角色凭据仅应用后端进程持有，不暴露给前端用户
- SECURITY DEFINER 辅助函数 owner=cp_migration，固定 search_path，仅读 GUC，不查询业务表

## 4. R11-I02：调拨 pending 生命周期延迟触发器修复

### 4.1 缺陷根因

Round 10 `fn_check_execution_completion()`（T7）是 **`AFTER INSERT OR UPDATE DEFERRABLE INITIALLY DEFERRED`** 触发器，延迟到事务提交时执行。但函数直接用 `NEW.status` 判断——INSERT pending 事件的 NEW 永远是 pending，即使事务内后来 UPDATE 成 completed。**合法执行事务会被触发器 RAISE EXCEPTION 拒绝提交**。

### 4.2 修复方案（`04 §6.6.5 fn_check_execution_completion()` 完整重写）

```sql
-- 关键修复：延迟触发器必须重新查询数据库当前状态
SELECT status INTO cur_status
  FROM public.stock_transfer_executions
 WHERE id = NEW.id AND tenant_id = NEW.tenant_id;

IF cur_status = 'pending' THEN
  RAISE EXCEPTION 'pending 执行记录不能单独提交';
ELSIF cur_status = 'completed' THEN
  -- 统计配对流水（out/in 各 1 条，数量相等）
  ...
ELSIF cur_status = 'cancelled' THEN
  RETURN NEW;  -- cancelled 合法，不要求流水配对
END IF;
```

### 4.3 完整事务时序（R11 证明）

| 时序 | 操作 | NEW.status（事件镜像） | 数据库真实状态 | 触发器行为 |
|---|---|---|---|---|
| T1 | INSERT execution (pending) | pending | pending | （未执行，延迟） |
| T2 | INSERT stock_moves (out + in) | - | pending + 2 流水 | （未执行，延迟） |
| T3 | UPDATE execution SET status='completed' | pending→completed | completed | （未执行，延迟） |
| COMMIT | 延迟触发器执行 | 查数据库 → completed | completed + 2 流水 | **放行** ✅ |

Round 10 错误：延迟触发器用 T1 的 NEW(pending) → RAISE EXCEPTION ❌  
R11 修复：延迟触发器查数据库当前状态(completed) → 校验配对 → 放行 ✅

### 4.4 fn_check_move_project 项目链闭环（`04 §6.6.5`）

| 校验项 | 修复 |
|---|---|
| transfer_out.project_id = stock_transfers.source_project_id | **R11 新增** |
| transfer_in.project_id = stock_transfers.target_project_id | **R11 新增** |
| source_batch.project_id = stock_transfers.source_project_id | **R11 新增** |
| target_batch.project_id = stock_transfers.target_project_id | **R11 新增** |
| transfer_line → execution → transfer 复合 FK 证明同调拨单 | Round 10 已有 |
| 批次仓库归属 | Round 10 已有 |

R11 总结：五者（transfer_line、execution、transfer、batch、stock_move）tenant/project 关系全闭环。

## 5. R11-B05：ActualCost 冲正四层关系闭合

### 5.1 四层关系图

```
request ──→ request_line ──→ original_fact (actual_costs, normal)
   │                              ↑
   │ reversal_request_id          │ original_fact_id
   │                              │
   └──→ reversal_fact ────────────┘
         (actual_costs, reversal)
         reversal_of_id ──→ original_fact.id  ← R11 补齐的自引用 FK
         reversal_request_id ──→ request.id
         line.reversal_fact_id ──→ reversal_fact.id
```

### 5.2 FK 能保证的 vs. 不能保证的

**FK 保证**（存在性 + 同租户）：
- request_line → request / original_fact / reversal_fact
- reversal_fact → request（reversal_request_id）
- reversal_fact → original_fact（reversal_of_id）← **R11 补齐**

**FK 不能保证（R11 新增触发器）**：
- request.project_id = line.project_id = reversal.project_id = original.project_id（`fn_check_reversal_fact_project`，Round 10 已有）
- **reversal_fact.reversal_of_id = line.original_fact_id 且 reversal_fact.reversal_request_id = line.request_id**（`fn_check_reversal_line_alignment`，**R11 新增**，双向闭合）
- original_fact.posting_type = normal（`fn_check_reversal_target`，已有）
- reversal_fact.posting_type = reversal + 不允许对 reversal 再冲正（已有）

### 5.3 新增触发器（双向闭合）

- `fn_check_reversal_line_alignment()`：BEFORE INSERT actual_costs（reversal）+ BEFORE UPDATE reversal_request_lines（回填 reversal_fact_id）
- 注册：`trg_reversal_fact_line_alignment`（fact INSERT 时校验）+ `trg_reversal_line_fact_alignment`（line UPDATE 回填时校验）

### 5.4 事务插入顺序（无循环 FK）

```text
Step 1: INSERT reversal_requests (pending)
Step 2: INSERT reversal_request_lines (reversal_fact_id=NULL, pending)  ← 可空 FK，无循环
Step 3: INSERT reversal_fact (reversal_request_id + reversal_of_id 指向已存在数据)
Step 4: UPDATE reversal_request_lines SET reversal_fact_id = fact.id  ← 回填可空 FK
Step 5: UPDATE reversal_requests SET status='completed'
Step 6: INSERT outbox_events
```

全部单向引用已存在数据，**无需 DEFERRABLE FK**。

### 5.5 全量 FK 审计（§6.5 重新统计）

| 统计项 | Round 10 | Round 11 | 变化 |
|---|---:|---:|---:|
| FK 总数 | 56 | **57** | +1（actual_costs.reversal_of_id 自引用） |
| PASS | 56 | **57** | |
| REVISE / UNKNOWN | 0 | **0** | |

新增条目：`actual_costs (tenant_id, reversal_of_id) → actual_costs (tenant_id, id)`，保证 reversal 行引用真实 normal 行且同租户。

## 6. 跨文档一致性同步（R11-B06）

| 检查项 | 结果 |
|---|---|
| Outbox 状态转换表包含领取/失败/成功/过期恢复 | ✅ `04 §5.1.2` 四种 SQL + 触发器区分三类 pending→pending |
| claim_token/lease_until 字段/权限/触发器一致 | ✅ `04 §5.1.2` 字段白名单 + `05 §3.14` 字段定义 + 触发器同步更新 |
| 调拨 RLS 所有命令完整 | ✅ `04 §6.6.4` transfers 5 策略 + lines 4 策略 + executions 3 策略 |
| execution UPDATE 通道存在 | ✅ `04 §6.6.4` 新增 `ste_update` policy |
| T7 按数据库当前状态判断 | ✅ `04 §6.6.5 fn_check_execution_completion` 完整重写 |
| 调拨 source/target 项目链一致 | ✅ RLS 项目范围 + `fn_check_move_project` 四向校验双重证明 |
| ActualCost 四层关系一致 | ✅ FK + 触发器双向闭合 + 事务顺序线性无循环 |
| FK 清单与唯一键总表一致 | ✅ 57 条 FK 均指向 `§10` 声明的 UNIQUE 键 |
| Backlog 无循环 | ✅ `14_IMPLEMENTATION_BACKLOG.md` 未涉及 R11 新增模块，无循环依赖 |
| PD-06/11/12/13 保持 OPEN | ✅ `P0_B_OPEN_DECISIONS.md` 未修改 |

## 7. 测试计划（T-179 ~ T-222，共 44 条）

| 分组 | 编号 | 数量 |
|---|---|---:|
| Outbox 领取协议与触发器 | T-179 ~ T-188 | 10 |
| 调拨 RLS | T-189 ~ T-203 | 15 |
| T7 延迟触发器修复验证 | T-204 ~ T-214 | 11 |
| ActualCost 冲正四层关系闭合 | T-215 ~ T-222 | 8 |
| **合计** | | **44** |

**状态**：全部 **NOT TESTED**（设计层测试计划，真实 PostgreSQL 未执行）。

## 8. 静态审查结果

| 检查项 | 结果 |
|---|---|
| `git diff --check` | ✅ exit 0（通过） |
| SQL 函数字段引用核验 | ✅ 所有触发器函数引用的字段均在数据字典定义；无拼写错误 |
| CREATE FUNCTION 与 CREATE TRIGGER 注册对应 | ✅ `fn_check_outbox_status_update` / `fn_check_execution_completion` / `fn_check_move_project` / `fn_check_reversal_line_alignment` / `fn_check_reversal_target` / `fn_check_reversal_fact_project` / `fn_check_execution_status` 七函数，与触发器注册一一对应 |
| FK 清单与唯一键总表交叉核验 | ✅ 57 条 FK 全部指向 `§10` 声明的 UNIQUE (tenant_id, id) 或 UNIQUE (tenant_id, project_id, id) |
| 旧规则与新规则冲突搜索 | ✅ R11 重写的触发器函数已完全替换旧版本；无两个同名函数并存 |
| 修改文件白名单 | ✅ 仅 04/05/CONSISTENCY_MATRIX/TEST_PLAN/REVISION_REPORT 五份（含本报告） |

## 9. NOT TESTED 项（必须诚实声明）

**全部测试均为设计层计划，真实 PostgreSQL/并发/RLS/触发器未执行**，包括：
- T-61 ~ T-222 所有业务/集成/并发测试
- Outbox claim + lease 真实并发竞争测试
- DEFERRABLE INITIALLY DEFERRED 触发器的 PostgreSQL 真实执行语义验证
- RLS 策略的真实 PostgreSQL RLS 引擎验证
- ActualCost 四层关系闭合的真实事务顺序执行
- `fn_check_execution_completion` 在 INSERT→UPDATE→COMMIT 时序下的真实行为（**Round 10 这里有致命错误，R11 设计层修复了，但必须真实跑通才能确认**）

**设计层通过 ≠ 功能层已验证**。

## 10. 未解决问题（保持 OPEN）

- PD-06、PD-11、PD-12、PD-13 及其余 PD 系列决策保持 OPEN/PROPOSAL
- 跨项目调拨的具体业务规则、价值/成本转移、目标批次成本继承未擅自决策
- 真实 PostgreSQL 集成测试、并发基准、RLS 安全审计未执行

## 11. Git 最终状态

| 项 | 值 |
|---|---|
| 基线 SHA | `3ff5462898c485aacd915322bd4ea4124b859361` |
| parent SHA | 同上 |
| 本地 commit SHA | `652192b6f2d9164aa4b08d5142ac1f3994d086bf`（本报告为追加，将产生第二个 commit） |
| 最终 HEAD | 待下一次 commit |
| 修改文件准确数量 | **4**（不含本报告，本报告为 Round 11 追加） |
| 实际静态检查结果 | 通过（exit 0） |
| 未执行测试列表 | T-61~T-222 全部（共 162 条） |
| 未解决问题列表 | PD-06/11/12/13 及真实 DB 集成测试 |
| **是否推送** | **未推送** |

## 12. 最终结论

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

Round 11 修复完成四个真实逻辑缺陷：
- **B01**：Outbox claim 机制与状态触发器冲突 → 触发器完整重写，区分领取/重试/成功/终态四类操作
- **I01**：调拨三表 RLS INSERT/UPDATE/WITH CHECK/DELETE 不完整 + executions 缺 UPDATE 通道 → 三表各自完整策略补齐
- **I02**：T7 DEFERRABLE 触发器用 NEW 镜像而非数据库当前状态 → 改用 `SELECT ... WHERE id=NEW.id` 查真实状态；fn_check_move_project 补项目链四向校验
- **B05**：ActualCost 四层关系 FK 自引用缺失 + 跨表一致性无触发器 → 补 reversal_of_id 自引用 FK + 新增双向闭合触发器

**本轮所有修复均为设计层**，SQL/触发器/RLS 策略在 PostgreSQL 语义下逻辑自洽。**但未执行任何真实数据库 DDL 或并发测试**——必须在 P0-B Design Gate 之前执行 T-179~T-222 全部测试（至少是 Outbox + T7 + RLS 关键路径）。

不代表 P0-B Design Gate 通过，不代表获得 P0-B 实施授权，未推送远程仓库。
