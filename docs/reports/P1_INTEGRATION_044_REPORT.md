# P1-INTEGRATION-044 交付报告：专业分包费显式 WBS 归集

## 一、任务结论

P1-INTEGRATION-043 已把已确认专业分包费纳入项目综合实际成本，但全部金额只能停留在项目级「WBS 未分配专业分包费」——成本支出 `Expense` 没有任何 WBS 字段。本轮增加**由用户显式发起、经项目归属校验、可追溯**的 WBS 归集能力，使专业分包费能够进入具体 WBS 任务成本节点，同时保持：

- 项目级综合实际成本总额不因归集增减；
- WBS 已归集 + WBS 未归集 = 项目已确认专业分包费总额（守恒）；
- 不推断归属、不自动分摊、不改 WBS 进度、不伪造施工证据。

通过标准逐项核对：显式 WBS 归集可用（POST 归集 + 树节点计入）✔；跨项目归集被拒绝（422）✔；项目总额不因归集改变（归集前后 `project_actual_cost` 相等）✔；已归集与未归集金额守恒（`subcontract_conserved=true`）✔；更正、取消、并发和幂等规则正确 ✔；043 原有 18 项专项测试继续通过 ✔；后端全量 1514 passed、前端 778 passed、CI 两个工作流 success ✔。

## 二、实施前核查结果

| 检查项 | 实际实现 |
| --- | --- |
| `Expense` 是否有 WBS 字段 | **没有**。字段为 id/project_id/code/subject_id/subject_name/contract_id/name/amount/spent_on/payee/handler/description/status/confirmed_at/corrected_at/created_at/updated_at/corrections |
| `ExpensePatch` 是否接受 WBS | 不接受。Pydantic 默认忽略未知字段，`PATCH` 传 `wbs_task_id` 不报错也不生效——因此**不能**把 PATCH 当作归集入口 |
| 专业分包费识别 | `CostSubject.subject_type == "subcontract"`（043 已建立，本轮沿用） |
| 支出生命周期 | `draft` → `confirmed`（成本模块确认接口）→ `cancelled`（取消接口）；更正写入 `corrections` 并更新 `amount` 为最终有效金额 |
| WBS 仓储 | `TaskRepository.get(project_id, task_id)` / `list_tasks(project_id)`；任务按项目隔离，跨项目 `get` 返回 404 |
| 实际成本服务 | `ActualCostService` 只读组合材料/人工/分包来源；`_subcontract_confirmed` 043 中把全部金额记为未分配 |

## 三、修改文件

### 后端（新增）

- `apps/api/app/modules/subcontract_wbs_allocation.py`：归集记录模型、内存仓储、只读服务。
- `apps/api/app/api/subcontract_wbs_allocation.py`：`/projects/{project_id}/subcontract-wbs-allocations` 路由。
- `apps/api/tests/test_actual_cost_subcontract_wbs_044.py`：22 项端到端专项测试。

### 后端（修改）

- `apps/api/app/modules/actual_cost.py`：节点新增分包费直接/后代/合计与计数；`wbs_tree` 只把有效归集记录计入节点；树新增 `wbs_allocated_subcontract_expense_count`、`subcontract_conserved`；月度明细新增归集状态字段与已归集/待归集金额；规则文本更新。
- `apps/api/app/main.py`：装配 `subcontract_wbs_allocation_repository`、`subcontract_wbs_allocation_service`，并把仓储注入 `ActualCostService`。

### 前端（新增）

- `apps/web/src/app/(app)/cost/subcontract-wbs-allocation-panel.tsx`：WBS 归集操作面板。
- `apps/web/tests/components/actual-cost-subcontract-wbs-allocation.test.tsx`：12 项前端专项测试。

### 前端（修改）

- `apps/web/src/lib/api-client.ts`：043 类型补 044 字段，新增归集 API 类型与函数。
- `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx`：树新增专业分包费三列、守恒提示、节点直接分包费明细、挂载归集面板。
- `apps/web/src/app/(app)/cost/actual-cost-month-detail.tsx`：分包明细新增「归集状态」列与「分包归集汇总」。
- `apps/web/src/app/(app)/cost/actual-cost-trend-panel.tsx`：趋势月度明细新增「专业分包费明细」块。
- 测试夹具：`actual-cost-tree.test.tsx`、`actual-cost-comparison.test.tsx`、`actual-cost-monthly-details.test.tsx`、`actual-cost-report.test.tsx`。

## 四、归集规则实现

### 4.1 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/projects/{project_id}/subcontract-wbs-allocations/records` | 显式归集 / 更正归集（唯一写入口） |
| GET | `/projects/{project_id}/subcontract-wbs-allocations/expenses` | 本项目专业分包费支出及归集状态 |
| GET | `/projects/{project_id}/subcontract-wbs-allocations/expenses/{expense_id}` | 单笔归集状态与完整历史 |
| GET | `/projects/{project_id}/subcontract-wbs-allocations/records` | 归集记录（含已被取代的历史） |

入参（`extra="forbid"`）：`expense_id`、`wbs_task_id`、`request_id`、`note`。

### 4.2 校验与拒绝

| 场景 | 结果 |
| --- | --- |
| 支出不存在（或不属于本项目） | 404「成本支出不存在」 |
| WBS 任务不存在 | 404「WBS 任务不存在或不属于当前项目」 |
| WBS 任务属于其他项目 | 422「不允许跨项目归集」 |
| 支出科目类型非 `subcontract` | 422「只有科目类型为专业分包费的成本支出可以归集 WBS」 |
| 同一 `request_id` 参数不同 | 422「request_id 已存在但请求参数不同」 |
| 同一支出同一任务重复提交（任意 `request_id`） | 201，`idempotent_replay=true`，返回原记录，不新增 |

### 4.3 幂等与并发

- 幂等身份 = `(project_id, request_id)`，并记录参数指纹；重放返回原记录。
- 唯一性判断与记录追加在**同一** `RLock` 临界区内完成，12 线程并发提交同一支出最终只有 1 条有效记录、节点金额不翻倍。
- 锁顺序：归集仓储锁 → 成本仓储锁（读支出/科目）→ WBS 仓储锁（读任务）；成本与 WBS 仓储只被只读调用且不回调用集仓储，无锁反转。

### 4.4 可追溯的更换归属

- 有效归集记录被更换时标记 `superseded=true`、`superseded_by_record_id`，新记录 `operation="reallocate"` 并保存 `previous_wbs_task_id/previous_record_id`。
- 同一支出最多 1 条有效记录；历史记录全部保留，可通过 `GET .../expenses/{id}` 或 `GET .../records?expense_id=` 追溯。

### 4.5 生命周期

| 支出状态 | 归集状态 | 计入 WBS 节点 | 计入项目总额 |
| --- | --- | --- | --- |
| draft | `allocated_draft`（已归集，草稿支出，不计入实际成本） | 否 | 否 |
| confirmed | `allocated`（已归集） | 是 | 是 |
| confirmed 无归集 | `unallocated`（待归集 WBS） | 否 | 是 |
| cancelled | `allocated_cancelled`（已归集但支出已取消） | 否 | 否 |

- 更正金额：归集记录**不保存金额**，节点金额始终取 `Expense.amount`（更正后即最终有效金额），不会重复累计。
- `source_changed`：只影响 041 转换记录的来源状态，归集记录不被自动改写；测试验证来源变更后归集仍指向原任务、历史条数不变。

## 五、WBS 归集金额守恒验证

树接口 `GET /projects/{id}/actual-costs/wbs-tree`：

- `project_subcontract_cost` = 全部有效已确认分包支出金额之和；
- `wbs_allocated_subcontract_cost` = 其中存在有效归集记录且任务属于本项目的部分；
- `wbs_unallocated_subcontract_cost` = 其余部分；
- `subcontract_conserved` = `allocated + unallocated == project_subcontract_cost`；
- `project_actual_cost` = `project_material_cost + project_labor_cost + project_subcontract_cost`（归集前后不变）。

测试断言：`_assert_conserved()` 在 20 项用例中逐项校验；`test_conservation_with_multiple_expenses_and_partial_allocation` 验证 1000 已归集 + 1500 未归集 = 2500 项目总额；`test_tree_hierarchy_boundaries` 验证父子不重复累计（根节点 `total_subcontract_cost` = 1500，而非各节点之和 3000）。

节点口径：直接成本仅含直接归属该任务的分包费；后代成本 = 全部后代合计（不含自身直接）；含下级合计 = 直接 + 后代。

## 六、测试与验证结果（实际执行）

### 6.1 后端

| 命令 | 结果 |
| --- | --- |
| `pytest tests/test_actual_cost_subcontract_wbs_044.py -q` | **22 passed** |
| `pytest tests/test_subcontract_cost_snapshot_041.py tests/test_subcontract_cost_integration_041.py tests/test_subcontract_cost_lifecycle_042.py tests/test_actual_cost_subcontract_043.py tests/test_actual_cost_subcontract_wbs_044.py tests/test_actual_cost_tree.py tests/test_actual_cost_trend.py tests/test_actual_cost_monthly_details.py tests/test_actual_cost_alerts.py tests/test_cost.py tests/test_wbs.py -q` | **290 passed** |
| 后端全量（忽略 `test_b1_database.py`、`test_infra_connections.py`，取消 `test_readiness_checks_real_dependencies`） | **1514 passed, 1 deselected** |
| `ruff check app tests` | All checks passed |
| `ruff format --check`（本轮 4 个文件） | 4 files already formatted |
| `mypy app` | Success: no issues found in 76 source files |

044 专项覆盖（对应任务书 20 类）：未归集保留项目级金额、显式归集进入正确节点、总额不变、守恒、跨项目拒绝、不存在任务拒绝、非分包科目拒绝（参数化 4 种）、draft 不计入后确认计入、cancelled 移除、更正只计最终金额、更换归属原节点扣除新节点增加、request_id 幂等与参数冲突、12 线程并发不重复、source_changed 不改写、按 `spent_on` 归月不受影响、空 WBS/根/叶子/父子边界、重复查询不写状态、材料人工不受影响、归集后预警移除未分配提示。

### 6.2 前端

| 命令 | 结果 |
| --- | --- |
| `vitest run tests/components/actual-cost-subcontract-wbs-allocation.test.tsx` | **12 passed** |
| `vitest run`（全量） | **44 files / 778 tests passed** |
| `eslint .` | 通过 |
| `tsc --noEmit` | 通过 |
| `next build` | 构建成功 |

前端专项覆盖：树展示直接/子任务/合计分包费与守恒提示、守恒失败提示、归集前预览（项目/支出编号/金额/目标 WBS）、目标 WBS 下拉仅含本项目节点、归集成功后刷新树与列表、提交中禁用按钮防重复、失败保留输入且重试复用同一 `request_id`、幂等重放提示、已归集支出更换归集、待归集状态、项目切换清空选择并丢弃迟到响应、节点直接分包费明细、月度明细归集状态与已归集/待归集汇总。

## 七、CI

| 工作流 | Run ID | Job | 状态 |
| --- | --- | --- | --- |
| backend-ci | 52105824172 | api-test | success |
| backend-ci | 52105824172 | worker-test | success |
| backend-ci | 52105824172 | compose-validate | success |
| frontend-ci | 52105824175 | web-check | success |

功能提交：`59c8a47` `feat(actual-cost): allocate subcontract expenses to wbs`

> 提交与 CI 通过只表示代码与自动化测试通过，**不代表**任何数据库授权、迁移许可或生产环境可用性。

## 八、数据库治理边界

- 继续使用 InMemory Repository，数据仅存进程内存，服务重启即丢失。
- 未连接业务 PostgreSQL，未执行任何 DDL、DML、upgrade、downgrade。
- 未新增 ORM 模型、migration、数据库表、索引、触发器或 RLS。
- 未改变 B1/B2/B3 授权状态。
- 未修改 041 付款转换规则与金额/日期/科目口径。
- 不自动确认成本支出，不生成付款、发票或结算。
- 不修改 WBS 进度、施工日志或任何施工执行证据。
- 归集为单进程内存并发安全（`RLock`），**不**宣称解决多实例/多进程并发与持久化一致性问题。

## 九、尚未解决的问题与限制

1. **持久化**：归集记录仅存内存，重启丢失；后续若落地数据库需另行授权并设计表结构、唯一约束与并发控制。
2. **多实例**：当前幂等与并发保护只在单进程内有效，多实例部署需要数据库级唯一约束或分布式锁，本轮未实现也未宣称。
3. **归集撤销**：本轮只支持「更换归集」，不支持显式「取消归集、恢复为待归集」。如需要，应在后续任务中增加独立的撤销操作并保留历史，不应复用更换接口伪造。
4. **归集金额口径**：归集记录不保存金额快照，始终跟随支出最终有效金额。若业务需要「归集时金额」与「当前金额」比对审计，需要新增字段并明确口径。
5. **WBS 任务删除**：若已归集任务之后被删除，树查询会把该记录按未分配处理（不猜测归属），但不会自动清理归集记录；`subcontract_conserved` 仍为 true。该场景本轮未单独测试。
6. **前端**：归集面板按项目加载全部专业分包费支出，未做分页；支出量很大时需要分页或筛选。
