# P1-INTEGRATION-042 交付报告：分包成本草稿与实际成本统计生命周期闭环

结论：**P1-INTEGRATION-042 = PASS**

分包付款转换生成的 draft 成本支出在成本模块显式确认前，不进入任何已确认实际成本口径
（成本汇总、成本分析月度、成本预警、预算执行对比、综合实际成本预警、WBS 实际成本树、
月度实际成本明细）；确认后按成本模块既有规则正常计入。**本轮未修改任何业务代码**，
现有实现与测试已满足目标，仅补充端到端专项测试。

## 1. 原有实现核查结果

| 核查点 | 结论 | 依据 |
| --- | --- | --- |
| draft 支出是否被实际成本统计排除 | 是 | `cost.py` 汇总仅累加 `status == "confirmed"`；draft 单独进入 `unconfirmed_expense_total` 与 `by_month.draft_amount` |
| confirmed 支出是否正常进入项目实际成本 | 是 | `summary()` / `analysis()` 对 confirmed 累加金额、按科目与月度分行 |
| draft → confirmed 是否只允许成本模块既有确认流程 | 是 | 唯一入口 `POST /projects/{id}/cost/expenses/{id}/confirm`；分包 041 模块仅暴露预览与转换三个路由，无确认接口 |
| 已确认支出是否进入正确科目、归属日期与项目统计 | 是 | 转换时 `subject_id` 取项目现有专业分包费科目，`spent_on = paid_at.date()`；确认只改 `status` / `confirmed_at`，不改金额、科目、日期 |
| 来源变更是否保留历史成本快照且不重复计入 | 是 | 转换记录 `source_changed` 只做标记；`_view` 只读；不修改成本支出，不允许再次转换（409） |
| 确认、冲正、统计刷新是否存在缓存或状态传播问题 | 无 | `CostRepository` 所有统计方法在同一 `RLock` 内直接遍历当前支出集合，无缓存层；确认/更正/取消即时生效 |

统计口径与来源的对应关系（均为现有实现，未改动）：

- 成本模块 `GET /cost/summary`：`confirmed_expense_total`、`unconfirmed_expense_total`、
  `remaining_budget`、`execution_rate`（仅 confirmed）；
- 成本模块 `GET /cost/analysis`：按科目 / 合同 / 月度的 `confirmed_amount` 与 `draft_amount` 分列；
- 成本模块 `GET /cost/alerts`：基于 summary 的执行率（仅 confirmed）与科目 confirmed 金额；
- 实际成本 `GET /actual-costs/budget-comparison`：实际成本 = 材料归集净额 + 人工费分摊有效金额；
- 实际成本 `GET /actual-costs/wbs-tree`：按 WBS 任务归集材料与人工费分摊，不读取支出；
- 实际成本 `GET /actual-costs/trend`、`/monthly-details`：材料与人工费，不读取支出；
- 实际成本 `GET /actual-costs/alerts`：复用树与预算执行对比。

即：**分包支出（无论 draft 还是 confirmed）不会进入材料 / 人工口径**，也不会自动生成 WBS 分摊；
它在成本模块口径内按 confirmed 计入项目已确认成本。

## 2. 实际修改文件

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `apps/api/tests/test_subcontract_cost_lifecycle_042.py` | 新增 | 042 专项端到端测试，12 项，全部经真实 `create_app()` + `TestClient` |

未修改：`subcontract_cost.py`、`cost.py`、`actual_cost.py`、任何 API 路由、前端、付款状态机、
成本确认与冲正逻辑。未新增 ORM / migration / 表 / 索引 / 触发器 / RLS。

## 3. draft 与 confirmed 的统计差异

| 口径 | draft | confirmed |
| --- | --- | --- |
| `cost/summary.confirmed_expense_total` | 不计入 | 计入 |
| `cost/summary.unconfirmed_expense_total` | 计入 | 不计入 |
| `cost/summary.remaining_budget` / `execution_rate` | 不影响 | 影响 |
| `cost/analysis.by_subject` | `draft_amount` | `confirmed_amount` |
| `cost/analysis.by_month` | `draft_amount` | `confirmed_amount` |
| `cost/alerts`（超预算 / 接近预算 / 科目超支） | 不触发 | 可触发 |
| `actual-costs/budget-comparison.actual_cost_total` | 不含 | 不含（仅材料 + 人工） |
| `actual-costs/wbs-tree` | 不含 | 不含（仅材料 + 人工） |
| `actual-costs/trend`、`monthly-details` | 不含 | 不含（仅材料 + 人工） |
| `actual-costs/alerts` | 不触发 | 不触发 |

## 4. 新增测试及真实执行结果

`apps/api/tests/test_subcontract_cost_lifecycle_042.py`，**12 passed**：

| # | 用例 | 验证点 |
| --- | --- | --- |
| 1 | `test_conversion_creates_draft_expense` | 转换后支出为 draft、`confirmed_at` 为空、金额 = 041 快照净额 |
| 2 | `test_draft_not_in_confirmed_actual_cost` | 汇总已确认 0.00、草稿 1000.00、余额 = 预算；科目 confirmed 0.00；实际成本树与预算执行对比 0.00 |
| 3 | `test_draft_not_in_monthly_trend` | 成本分析月度 confirmed 0.00 / draft 1000.00；实际成本趋势、月度明细 0.00 |
| 4 | `test_draft_not_trigger_confirmed_cost_alerts` | 预算 100 元 + 草稿 1000 元：不触发 over_budget / near_budget / actual_cost_* 预警，执行率 0.00 |
| 5 | `test_draft_not_in_wbs_actual_cost` | WBS 树无节点、归集金额 0.00、无自动人工费分摊记录 |
| 6–7 | `test_confirm_via_cost_module_enters_actual_cost` | 经既有确认接口确认后进入统计；金额、科目、项目、`spent_on` 与 041 快照一致 |
| 8 | `test_repeated_confirm_not_double_counted` | 重复确认 422；转换接口重转 409；已确认总额仍 1000.00 |
| 9 | `test_source_change_does_not_rewrite_costs` | 真实 PATCH 合同名称后 `source_changed=true`，草稿与已确认支出的金额 / 日期 / 科目 / 名称 / 收款方均不变；已确认仅 2000.00、草稿 1000.00 |
| 10 | `test_correction_keeps_statistics_consistent` | 确认 1000 → 更正 800：统计 800.00，保留 before 1000；取消后统计 0.00 |
| — | `test_draft_correction_rejected_but_deletable` | 草稿走更正 422（提示草稿请直接编辑），可删除 |
| 11 | `test_projects_are_isolated` | 另一项目汇总、转换记录、实际成本树均为空；跨项目确认 404 |
| 12 | `test_other_sources_unaffected` | 人工费 300 确认 + 分摊 300 不受影响；分包确认后 `confirmed_expense_total` = 1300.00，而实际成本树人工仍 300.00、材料 0.00；人工分摊支出列表只含人工费支出 |

所有断言均通过真实 HTTP API 读取统计结果，未直接测试孤立过滤函数。

本地验证汇总：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 042 专项 | `pytest tests/test_subcontract_cost_lifecycle_042.py` | 12 passed |
| 相关回归（成本、041 两项、实际成本树/趋势/预警/月度明细、人工分摊、材料归集、分包） | `pytest` 上述 13 个文件 | 313 passed |
| 后端全量 | `pytest tests --ignore=test_b1_database --ignore=test_infra_connections --deselect test_health::test_readiness_checks_real_dependencies` | 1474 passed, 1 deselected |
| Ruff | `ruff check app tests` | All checks passed |
| Mypy | `mypy app` | no issues found in 74 source files |

## 5. 成本确认和冲正的实际行为

- **确认**：`POST /cost/expenses/{id}/confirm` 只将 draft 改为 confirmed 并写 `confirmed_at`，
  不修改金额、科目、`spent_on`；重复确认与确认已取消支出均 422。
- **更正**：`POST /cost/expenses/{id}/corrections` 仅允许 confirmed，写入
  `before_amount` / `corrected_amount` / `reason` 历史后把金额改为更正后金额，统计只计更正后金额，
  不重复累计；草稿更正被拒绝。
- **取消**：`POST /cost/expenses/{id}/cancel` 将状态置为 cancelled，从所有统计口径移除；
  已取消支出不产生月度行。
- **删除**：draft 可删除；confirmed 受既有保护（422「已确认支出不能删除」），
  041 的补偿回滚只删除本次新建的草稿。
- 分包转换接口 **不** 调用确认，**不** 通过付款状态代替成本确认，**不** 将 draft 伪装为 confirmed。

## 6. 041 回归结果

| 检查 | 结果 |
| --- | --- |
| `test_subcontract_cost_integration_041.py`（含 FIX-01 9 项来源变化） | 45 passed |
| `test_subcontract_cost_snapshot_041.py`（FIX-02 快照并发） | 9 passed |
| `test_cost.py` + `test_cost_fix01.py` | passed |
| 实际成本树 / 趋势 / 预警 / 月度明细 | passed |
| 人工费分摊 / 人工费树 / 材料成本归集 | passed |
| 分包模块 `test_subcontract.py` | passed |
| 上述回归合计 | 313 passed |

041 的金额、日期、科目、幂等与来源快照口径均未改动。

## 7. CI 运行结果

| 流水线 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | 52088442900 | `f6f346f` | api-test | success |
| backend-ci | 52088442900 | `f6f346f` | worker-test | success |
| backend-ci | 52088442900 | `f6f346f` | compose-validate | success |

功能提交：`feat(cost): verify subcontract draft actual cost lifecycle` = `f6f346fd8bb6809453c8cbd0378a97a9eab8722c`

本轮未修改前端，`frontend.yml` 触发路径不含 `apps/api/**`，不触发 frontend-ci 属于预期。

## 8. InMemory、单进程与数据库治理限制

- 数据仍保存在进程内存的 InMemory Repository，**服务重启即丢失**；
- 并发验证仅覆盖单进程多线程，不宣称解决多实例 / 多进程并发；
- 统计方法在仓储锁内直接遍历内存集合，没有跨进程缓存，因此不存在缓存失效问题；
  引入持久化与缓存后需要重新验证一致性；
- 未连接业务 PostgreSQL，未执行 DDL / DML / upgrade / downgrade，未新增 ORM、migration、
  表、索引、触发器或 RLS，未改变 B1/B2/B3 授权状态；
- 未修改 WBS 进度，未生成 WBS 分摊；分包支出目前不计入材料 / 人工实际成本口径，
  后续若需要将专业分包费纳入 WBS 实际成本，属于新的集成任务。
