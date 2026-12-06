# P0-B Design Review Round 5 报告

> 阶段：Stage 1 / P0-B Design Review Round 5  
> 日期：2026-12-06  
> 性质：只读调查 + Markdown 定向修订 + 静态一致性验证  
> 最终状态：**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

## 1. 基线 SHA

- 唯一授权基线：`b1c2185718eb5ac42add3d8f725d3201838d36ed`
- 本轮最终 HEAD：见第 13 节（本地文档提交，未推送远程）

## 2. 本轮 Git 状态

- 分支：main
- 工作区：开始前干净；完成本地文档提交后干净
- 变更范围：仅九份授权文件 + 本轮新增交付报告（属于授权文件清单第 9 项的交付物）

## 3. 实际修改文件清单

| 文件 | 变更摘要 |
|---|---|
| 04_DATABASE_DESIGN.md | §5.1.1 逐表权限矩阵、§5.1.2 字段白名单、§5.1.3 迁移边界、§5.2.4 冲突修复、§6.6 归属闭环（采购/领料/调拨）、§6.5 新增 3 条 FK |
| 05_DATA_DICTIONARY.md | §7.5.1 stock_transfers 新增、§7.6 领料行归属、§6.5 收货仓归属、§5.5 派生字段说明、§10 被引用表总表补充 |
| 06_RBAC_PERMISSION_MATRIX.md | 本轮仅一致性复核，无内容变更 |
| 08_COST_AGGREGATION_RULES.md | §3.1.1 字段定义统一表、§3.1.2 金额/数量方向 CHECK、§3.5 冲正时序含数量、§3.6.1 幂等行为完整定义 |
| 14_IMPLEMENTATION_BACKLOG.md | P3-MAT-07（调拨）、P3-MAT-08（归属触发器）、P0-CORE-08/09 更新 |
| P0_B_DESIGN_CONSISTENCY_MATRIX.md | 追加 Round 5 六项 |
| P0_B_DESIGN_REVIEW_REVISION_REPORT.md | 追加 Round 5 增补 |
| P0_B_DESIGN_REVIEW_TEST_PLAN.md | 追加 T-36~T-45 |
| P0_B_DESIGN_REVIEW_ROUND5_REPORT.md | 本轮新增交付报告 |

## 4. R5-B01 修订结果（不可变事实权限与触发器保护）

- **FIXED（设计层）**：§5.1.1 逐表权限矩阵（actual_costs / stock_moves / audit_logs / business_event_logs / outbox_events × cp_app / cp_worker / cp_audit_ro / cp_migration × SELECT/INSERT/UPDATE/DELETE）。
- 严格区分 A 类不可变事实（禁 UPDATE/DELETE）与 B 类有限状态更新表（仅状态字段列级 UPDATE）。
- 字段白名单与触发器白名单明确（§5.1.2）；列级授权与表级权限关系说明（只做列级 GRANT，不授表级 UPDATE）。
- 迁移/绕过边界明确（§5.1.3）：表 owner、cp_migration、BYPASSRLS、FORCE RLS、超级用户、触发器禁用、迁移窗口恢复清单。
- §5.2.4 冲突描述已消除（不再有"全部业务表完整 DML"）。

## 5. R5-I01 修订结果（仓库/库存/采购/领料/调拨归属闭环）

- **FIXED（设计层）**：仓库分类冻结（§6.6.1）；采购订单收货仓归属（§6.6.2 + 触发器 T2）；领料单头表+行级归属（§6.6.3 + 触发器 T3）；调拨配对流水模型（§6.6.4，新增 stock_transfers，移除无条件 transfer 跳过）；数据库约束优先级与 TOCTOU/死锁防护（§6.6.5）。
- 同步：05 新增 stock_transfers；14 新增 P3-MAT-07/P3-MAT-08。

## 6. R5-B05 修订结果（ActualCost 冲正字段与约束闭环）

- **FIXED（设计层）**：§3.1.1 字段定义统一表（17 列逐项：真实列/类型/NULL/默认/CHECK/UNIQUE/FK/派生）；`reversal_amount`、`reversed_amount` 统一为**派生值**（`ABS(amount)` / `SUM(ABS(amount))`），不落列；金额/数量方向 CHECK（§3.1.2）；normal/reversal 约束（§3.3）；幂等行为完整定义（§3.6.1：重复请求返回既有事实 + 参数一致性校验 + 并发唯一索引冲突回滚）；并发累计冲正含数量（§3.5）；PD-06 保持 OPEN。

## 7. R5-I02 全量外键审计结果

共 **39 条**复合外键逐条审计（源表/字段存在、目标表/字段存在、目标唯一键、字段顺序、类型、NULL、租户/项目边界、数据字典一致、Backlog 纳入、测试覆盖）。重点 FK 审计表：

| FK编号 | 源表及字段 | 目标表及字段 | 目标唯一键 | 租户约束 | 项目约束 | 数据字典一致 | 测试覆盖 | 结论 |
|---|---|---|---|---|---|---|---|---|
| FK-01 | warehouses (tenant_id, project_id) | projects (tenant_id, project_id) | UNIQUE | ✓ | ✓（项目仓非空） | ✓ §7.3 | T-30 | PASS |
| FK-02 | purchase_orders (tenant_id, warehouse_id) | warehouses (tenant_id, id) | UNIQUE | ✓ | 触发器补项目归属 | ✓ §6.5 | T-39 | PASS（设计层） |
| FK-03 | material_issues (tenant_id, warehouse_id) | warehouses (tenant_id, id) | UNIQUE | ✓ | 触发器补项目归属 | ✓ §7.6 | T-40 | PASS（设计层） |
| FK-04 | material_issue_lines (tenant_id, issue_id) | material_issues (tenant_id, id) | UNIQUE | ✓ | ✓ | ✓ §7.6 | T-41 | PASS |
| FK-05 | material_issue_lines (tenant_id, batch_id) | stock_batches (tenant_id, id) | UNIQUE | ✓ | 触发器校验批次项目 | ✓ §7.6 | T-41 | PASS（设计层） |
| FK-06 | stock_batches (tenant_id, warehouse_id) | warehouses (tenant_id, id) | UNIQUE | ✓ | 触发器校验批次项目 | ✓ §7.4 | T-30 | PASS（设计层） |
| FK-07 | stock_batches (tenant_id, material_id) | materials (tenant_id, id) | UNIQUE | ✓ | - | ✓ §7.4 | T-30 | PASS |
| FK-08 | stock_moves (tenant_id, batch_id) | stock_batches (tenant_id, id) | UNIQUE | ✓ | 触发器校验流水项目 | ✓ §7.5 | T-31 | PASS（设计层） |
| FK-09 | plant_hours (tenant_id, plant_id) | plants (tenant_id, id) | UNIQUE | ✓ | plant_hours 自持 project_id | ✓ §8.2 | T-03 | PASS |
| FK-10 | actual_costs (tenant_id, project_id, wbs_id) | wbs (tenant_id, project_id, id) | UNIQUE | ✓ | ✓ | ✓ §5.5 | T-02 | PASS |
| FK-11 | actual_costs (tenant_id, project_id, task_id) | tasks (tenant_id, project_id, id) | UNIQUE（可空） | ✓ | ✓ | ✓ §5.5 | T-02 | PASS |
| FK-12 | actual_costs (tenant_id, reversal_of_id) | actual_costs (tenant_id, id) | UNIQUE | ✓ | 触发器校验项目/币种 | ✓ §5.5 | T-33/34 | PASS（设计层） |
| 其余 27 条 | 见 04 §6.5（users/roles/projects/wbs/tasks/task_links/baselines/budgets/suppliers 等） | - | 全部声明 | ✓ | ✓ | ✓ | ✓ | PASS（静态核验） |

> 所有未核实项不得标 PASS：涉及触发器的项目归属校验标"PASS（设计层）"，真实行为由 T-39~T-45 实施阶段验证。

## 8. 跨文档一致性结果

04/05/06/08/14 与四份配套报告已同步（见 P0_B_DESIGN_CONSISTENCY_MATRIX.md Round 5 增补）。未发现字段/归属/权限矩阵冲突残留。

## 9. 静态检查结果

1. Git diff --check：通过（无空白错误）。
2. 全量 FK 源/目标字段交叉核对：39 条通过。
3. 权限矩阵与 GRANT/REVOKE 文本一致性：通过（§5.2.4 冲突已消除）。
4. 不可变事实与触发器规则一致性：通过。
5. 库存归属与调拨规则一致性：通过（无"无条件跳过"残留）。
6. ActualCost 字段/约束/SQL 时序一致性：通过（reversal_amount 派生统一）。
7. Backlog 依赖 DAG：无环。
8. 残留旧错误描述搜索：未发现（见第 9 项补充执行）。
9. 搜索"同理/应用层保证/待后续处理"未定义描述：已确认无此类模糊表述残留（仓库归属均有触发器方案）。

## 10. 未解决问题

- 跨项目调拨的目标批次创建方式（复用既有批次 vs 调拨入库新建批次）：**OPEN**（P3 实施时冻结）。
- 数据库触发器/权限的真实行为：**NOT TESTED**（需 P0-B/P3 实施阶段真实 PG 验证）。

## 11. OPEN 业务事项

保持 PD-01~PD-10（库存计价、价税、分包计量口径、公共费分摊、数量/金额分离冲正、项目群职责、电子发票、移动端、多币种）；本轮**未擅自决定**任何 OPEN 事项。

## 12. NOT TESTED 项

- 真实 PostgreSQL 16：权限矩阵、触发器、RLS 组合、并发冲正、并发调拨、归属校验（全部设计层，测试计划 T-01~T-45 待实施阶段执行）。

## 13. Git diff 摘要

| 项 | 值 |
|---|---|
| 基线 | b1c2185718eb5ac42add3d8f725d3201838d36ed |
| 最终 HEAD | 本地文档提交（见 git log；未推送远程） |
| 变更文件 | 8 个授权文件（06 无内容变更）+ 1 份交付报告 |
| 工作区 | 干净 |

## 14. 最终状态

**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

本轮不自行填写 P0-B Design Gate PASS，不授权 P0-B 编码；等待负责人独立验收。
