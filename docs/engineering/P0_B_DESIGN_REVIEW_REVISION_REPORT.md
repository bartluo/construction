# P0-B Design Review 修订报告

> 阶段：Stage 1 / P0-B Design Review（Design Gate HOLD）  
> 日期：2026-12-06  
> 性质：只读调查 + 设计复核 + 文档修订 + 一致性校验 + 证据报告  
> 最终状态：**DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW**

## 1. 执行摘要

以仓库当前文件为基线（分支 main，HEAD `56ab046`，工作区干净），对五份核心设计文件完成修订，并生成四份报告。未修改任何业务代码、数据库、环境或依赖；未执行任何 DDL；未启用真实 RLS。

## 2. 修订前证据（Git 基线）

| 项 | 值 |
|---|---|
| 分支 | main |
| HEAD（完整） | `56ab0467d99e389b08c773b94a0c78e954fd14c0` |
| 工作区 | 干净（无用户未提交修改） |
| P0-A 已合并 | 是（`a0181ca`/`18e5b10`/`1942c48`/`db4cac5`/`c052fc8`/`56ab046` 在历史中） |
| 最近 10 条提交 | 见 `git log -10`（P0-A 提交为主） |
| 目标文件版本 | 04（80 行）、05（364 行）、06（88 行）、08（69 行）、14（120 行）修订前 SHA 已记录于执行过程 |

## 3. 原设计问题

| 编号 | 类别 | 问题描述 |
|---|---|---|
| BLOCKER-01 | 租户模型 | companies 与 tenant_id 定义歧义（companies 有 `uk_companies_tax_no(tenant_id?)` 写法，根实体不明确） |
| BLOCKER-02 | 外键 | 无系统性跨租户/跨项目复合外键约束，可能跨租户引用用户/供应商/仓库/单据 |
| BLOCKER-03 | RLS | RLS 只有一句话原则，缺数据库角色、策略、上下文生命周期与"无上下文失败关闭" |
| BLOCKER-04 | 授权 | project_teams 与 user_roles 职责重叠，存在授权来源冲突 |
| BLOCKER-05 | RBAC | 权限点命名不一致（`cost:actual:post` 与 `cost:actual_cost:post`、approve 混用） |
| BLOCKER-06 | 成本事实 | ActualCost 唯一约束 `(source_type,source_id,posting_type)` 与多行归集冲突 |
| ISSUE-01 | 库存计价 | 计价方法无业务依据，不得擅自批准 |
| ISSUE-02 | 价税 | 含税/不含税/税额/进项税规则未定义 |
| ISSUE-03 | 编号 | DocumentSequence.period 可空导致 PostgreSQL 唯一约束问题 |
| ISSUE-04 | 月结 | 状态机不完整（缺 reopened），并发边界未明确 |
| ISSUE-05 | Backlog | P0-A 已 PASS 但 P0 任务状态未同步 |
| ISSUE-06 | Backlog | P0-CORE-08 RLS 只依赖 CORE-04，依赖不完整 |
| ISSUE-07 | 表分类 | 原设计未逐表标记 TENANT_LEVEL/PROJECT_LEVEL 等类型 |

## 4. 本轮修订内容

| 文件 | 修订内容 |
|---|---|
| 04_DATABASE_DESIGN.md | 新增第 4 节租户根实体模型（companies.id=tenant_id、表类型六分类）；新增第 5 节 RLS（数据库角色、策略、上下文生命周期、无上下文失败关闭）；新增第 6 节跨租户外键一致性（复合外键 + DDL 示例 + 约束职责划分）；来源单据字段改为 source_line_id |
| 05_DATA_DICTIONARY.md | 通用字段模板按表类型区分 project_id；新增表类型总表；逐表标注类型；修订 companies/users/project_teams/user_roles/document_sequences/period_closes/warehouses/actual_costs 等；统一幂等约束为 `(tenant_id, idempotency_key)` |
| 06_RBAC_PERMISSION_MATRIX.md | 四层模型（Permission/Role/Data Scope/Business Constraint）；权限点命名统一；完整权限点清单；角色 × 权限点集合；project_teams/user_roles 唯一权威规则；职责分离规则；供应商默认无项目浏览权；系统管理员不含财务权限 |
| 08_COST_AGGREGATION_RULES.md | ActualCost 多行幂等模型统一；冲正模型（部分冲正 PROPOSAL）；库存成本边界（入库=存货、领料=成本、调拨不产生成本、盘盈不得伪造采购入库）；计价/价税标 OPEN；月结状态机统一（open→closing→closed/reopened）与并发边界 |
| 14_IMPLEMENTATION_BACKLOG.md | P0 任务加状态列；CORE-01/02/03/13/14 标 DONE 并引用 P0-A；CORE-04~12 详细化；CORE-08 依赖扩展为 04+06+07；供应商账号 P0/P3 依赖明确 |

## 5. BLOCKER 逐项结论

| BLOCKER | 结论 | 处理 |
|---|---|---|
| BLOCKER-01 | **已解决** | 04 第 4 节明确 companies.id=tenant_id、companies 无自身 tenant_id；05 companies/users/projects/project_groups/roles/permissions/suppliers/warehouses 归属逐一明确 |
| BLOCKER-02 | **已解决（设计层）** | 04 第 6 节给出复合外键方案、DDL 示例与约束职责；05 各表外键标注 `(tenant_id, ...)` 复合键 |
| BLOCKER-03 | **已解决（设计层）** | 04 第 5 节数据库角色、RLS 策略（USING/WITH CHECK）、事务级上下文生命周期、无上下文失败关闭、GUC 安全边界 |
| BLOCKER-04 | **已解决** | 06 第 2 节唯一权威规则：project_teams=任职权威，user_roles=角色授权，一致性约束与撤销行为明确 |
| BLOCKER-05 | **已解决** | 06 第 3/5 节统一 `module:resource:action` 命名，修复 `cost:actual:post` → `cost:actual_cost:post` |
| BLOCKER-06 | **已解决（设计层）** | 08 第 3 节唯一约束收敛为 `(tenant_id, idempotency_key)`，幂等键含 source_line_id；05 actual_costs 同步 |

## 6. ISSUE 逐项结论

| ISSUE | 结论 | 处理 |
|---|---|---|
| ISSUE-01 | **记录为 OPEN** | 08 第 6.2 节列三种计价方案与影响，建议 PROPOSAL（移动加权平均），待业务负责人确认 |
| ISSUE-02 | **记录为 OPEN** | 08 第 6.3 节区分含税/不含税/税额/税率/舍入/进项税，均未批准 |
| ISSUE-03 | **已解决（设计层）** | 05 第 3.10 节：`(tenant_id, doc_type, period)` 用 `NULLS NOT DISTINCT`（PG15+，基线 PG16 可用） |
| ISSUE-04 | **已解决（设计层）** | 08 第 5 节状态机统一含 reopened；05 period_closes 状态字段同步；并发边界用期间行锁 |
| ISSUE-05 | **已解决** | 14 第 1 节 P0-CORE-01/02/03/13/14 标 DONE 并引用 P0-A 证据 |
| ISSUE-06 | **已解决** | 14 第 1 节 P0-CORE-08 依赖改为 CORE-04/06/07；供应商账号 P0/P3 依赖明确 |
| ISSUE-07 | **已解决** | 05 表类型总表 + 逐表标注；04 第 4.2 节定义六种类型字段规则 |

## 7. 修改文件清单

| 文件 | 操作 |
|---|---|
| docs/engineering/04_DATABASE_DESIGN.md | 修订（重写，保留原规则） |
| docs/engineering/05_DATA_DICTIONARY.md | 修订（重写，保留原实体） |
| docs/engineering/06_RBAC_PERMISSION_MATRIX.md | 修订（重写，保留原角色与安全设计） |
| docs/engineering/08_COST_AGGREGATION_RULES.md | 修订（重写，保留原归集矩阵与 EVM 口径） |
| docs/engineering/14_IMPLEMENTATION_BACKLOG.md | 修订（P0 部分更新，P1-P5 保留） |
| docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md | 新增 |
| docs/engineering/P0_B_DESIGN_CONSISTENCY_MATRIX.md | 新增 |
| docs/engineering/P0_B_OPEN_DECISIONS.md | 新增 |
| docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md | 新增 |

未修改任何其他 Stage 0 文档（02/03/07/10/12/15/16 未改；ADR 状态未动）。

## 8. 未解决事项

全部未决事项汇总见 `P0_B_OPEN_DECISIONS.md`。核心未决：库存计价方法、价税口径、分包计量口径、公共费分摊权重、部分冲正数量/金额分离、项目群实体职责、移动端/多币种等延期功能。

## 9. 决策状态

- ACCEPTED：租户根实体模型、表类型分类、project_teams/user_roles 权威规则、权限命名规范、幂等唯一约束、月结状态机、P0-A DONE 事实。
- PROPOSAL：复合外键实施细节、RLS 策略 SQL、库存计价（移动加权平均）、部分冲正、DB 角色命名。
- OPEN：计价/价税/分包口径/公共费分摊/项目群职责等（见 OPEN_DECISIONS）。

## 10. 对后续 P0-B 实施的影响

1. P0-B 编码前必须先按 04/05 实现表类型与复合外键约束。
2. RLS（P0-CORE-08）必须在 CORE-04/06/07 之后实施，且真实 PG 隔离测试通过。
3. 权限点命名以 06 清单为准，代码中不得再出现 `cost:actual:post`。
4. ActualCost 唯一约束必须按 `(tenant_id, idempotency_key)` 落地，不得使用旧三列约束。
5. P0-B 实施仍需等待业务负责人对 OPEN 决策与 Design Review 的人工验收；**本报告不代表 P0-B 编码授权**。
