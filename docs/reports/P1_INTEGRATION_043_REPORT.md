# P1-INTEGRATION-043 交付报告：专业分包费纳入综合实际成本分析

- 任务：P1-INTEGRATION-043
- 分支：`main`
- 功能提交：`44af14d feat(actual-cost): include confirmed subcontract expenses`
- 结论：`P1-INTEGRATION-043 = PASS`

## 一、原有统计口径与缺口

修改前 `apps/api/app/modules/actual_cost.py`（P1-INTEGRATION-023/024/025/026/027/030）的口径：

| 接口 | 原有口径 |
| --- | --- |
| `GET /projects/{id}/actual-costs/wbs-tree` | 项目实际成本 = 材料归集净额 + 有效人工费分摊；节点只有材料/人工费字段 |
| `GET /projects/{id}/actual-costs/budget-comparison` | 综合实际成本对比预算，只含材料 + 人工费 |
| `GET /projects/{id}/actual-costs/trend` | 月度材料净额 + 人工费，`actual_cost = material + labor` |
| `GET /projects/{id}/actual-costs/monthly-details` | 月度材料明细 + 人工费明细 |
| `GET /projects/{id}/actual-costs/alerts` | 基于以上树的接近/超预算、未分配材料/人工、来源变更人工费预警 |

缺口：041/042 已确认专业分包费成本支出已经进入成本模块 `cost/summary` 与 `cost/analysis`，
但 `actual-costs` 完全未读取成本支出，项目综合实际成本缺少专业分包费这一重要来源，
预算执行对比、趋势、预警、月度明细同样缺失。

核查确认的数据结构（未臆造字段）：

- `Expense`（`apps/api/app/modules/cost.py`）字段：`id / project_id / code / subject_id /
  subject_name / contract_id / name / amount / spent_on / payee / handler / description /
  status("draft"|"confirmed"|"cancelled") / confirmed_at / corrected_at / corrections`；
  **没有任何 WBS 字段**，成本支出与 WBS 任务之间不存在可靠关联。
- `CostSubject.subject_type` 含 `"subcontract"`（专业分包费），是可靠的分类条件。
- `correct_expense` 直接改写 `Expense.amount` 并追加 `corrections` 历史；`cancel_expense` 置
  `cancelled`；`confirm_expense` 重复确认返回 422。统计只读取 `Expense.amount` 即“最终有效金额”，
  天然不会把 `before_amount` 与 `corrected_amount` 重复相加。
- 成本仓储全部在同一 `RLock` 内遍历内存集合，无缓存；实际成本接口是纯只读聚合，不写上游。

## 二、修改文件与实现说明

### 后端

| 文件 | 修改 |
| --- | --- |
| `apps/api/app/modules/actual_cost.py` | 新增 `SUBCONTRACT_SUBJECT_TYPE`、`SUBCONTRACT_RULE`；`ActualCostService` 新增 `_subcontract_expenses()`（读取本项目 `subject_type == "subcontract"` 的支出）、`_subcontract_confirmed()`（只取 confirmed 汇总）、`_subcontract_detail()`；`wbs_tree / budget_comparison / alerts / trend / monthly_details` 全部扩展专业分包费字段与规则文本；模块文档字符串同步 |
| `apps/api/app/api/actual_cost.py` | 路由文档字符串同步（路由本身不新增、不拆分） |
| `apps/api/tests/test_actual_cost_subcontract_043.py` | 新增 18 项端到端测试 |
| `apps/api/tests/test_subcontract_cost_lifecycle_042.py` | 一处 042 断言按 043 新口径更新（见第六节） |

新增字段（均为新增，未删除或改写原有字段）：

- `ActualCostTree`：`project_subcontract_cost`、`wbs_allocated_subcontract_cost`（恒 0）、
  `wbs_unallocated_subcontract_cost`、`wbs_unallocated_subcontract_count`、
  `confirmed_subcontract_expense_count`、`subcontract_rule`；`project_actual_cost` 口径升级为三类之和。
- `BudgetComparison`：`subcontract_actual_cost`、`wbs_unallocated_subcontract_cost`。
- `ActualCostAlertReport`：`subcontract_actual_cost`；新增预警类型 `unallocated_subcontract_cost`。
- `TrendMonthItem`：`subcontract_cost`、`cumulative_subcontract_cost`、`subcontract_expense_count`；
  `ActualCostTrend`：`subcontract_total`、`subcontract_expense_count`、`excluded_draft_subcontract_count/amount`、
  `excluded_cancelled_subcontract_count/amount`、`outside_range_subcontract_cost`。
- `ActualCostMonthlyDetails`：`subcontract_total`、`subcontract_expense_count`、
  `unallocated_subcontract_total`、`subcontract_details`（已确认逐笔明细）、
  `excluded_subcontract_details`（draft / cancelled 逐笔披露，`counted=false`）、`trend_subcontract_cost`。

### 前端

| 文件 | 修改 |
| --- | --- |
| `apps/web/src/lib/api-client.ts` | 同步上述类型 |
| `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx` | 新增「专业分包费（已确认支出）」卡片与「WBS 未分配专业分包费」提示区，标题与口径说明升级 |
| `apps/web/src/app/(app)/cost/budget-comparison-panel.tsx` | 组成说明加入专业分包费 |
| `apps/web/src/app/(app)/cost/actual-cost-alert-panel.tsx` | 组成说明加入专业分包费 |
| `apps/web/src/app/(app)/cost/actual-cost-trend-panel.tsx` | 区间合计、月度行、柱状图、明细抬头加入专业分包费 |
| `apps/web/src/app/(app)/cost/actual-cost-month-detail.tsx` | 汇总、口径核对、未分配说明加入专业分包费；新增专业分包费明细表与「未计入」披露区 |
| `apps/web/tests/components/*` | 7 个测试文件夹具同步，新增 043 专项前端用例 |

## 三、三类成本的计算口径

| 类别 | 来源 | 归月字段 | 计入条件 |
| --- | --- | --- | --- |
| 材料实际成本 | 材料成本归集记录净额（`Σ归集 − Σ冲正`） | `log_date` | 原有口径不变 |
| 人工实际成本 | 人工费 WBS 分摊记录 | 来源成本支出 `spent_on` | 原有口径不变（仅 `source_changed=false`） |
| 专业分包费 | 成本模块 `Expense` | `spent_on` | 科目 `subject_type == "subcontract"` 且 `status == "confirmed"`，金额取 `Expense.amount` |

**综合实际成本 = 材料实际成本 + 人工实际成本 + 已确认专业分包费**，三类互不重叠，
`project_actual_cost` 直接由三类项目级净额相加，不对 WBS 节点合计求和。

其他科目（人工费、材料费、机械、劳务分包等）的成本支出金额仍**不**按支出金额计入综合实际成本，
避免与材料归集、人工费分摊重复累计（与既有口径一致）。

## 四、draft / confirmed / cancelled / 更正后的统计差异

| 支出状态 | 综合实际成本 | 趋势 / 明细 | 预算对比 | 预警 |
| --- | --- | --- | --- | --- |
| draft | 不计入 | 不计入月份金额；`excluded_draft_subcontract_*` 与 `excluded_subcontract_details` 披露 | 不计入 | 不触发 |
| confirmed | 计入 | 计入 `spent_on` 所在月份 | 计入 | 参与接近/超预算与未分配预警 |
| cancelled | 不计入（取消即移除） | 当月金额移除，计入 `excluded_cancelled_subcontract_*` | 不计入 | 不触发 |
| confirmed 更正后 | 只计 `Expense.amount`（更正后金额） | 同 | 同 | 同 |

不重复累计：更正历史 `corrections`（`before_amount`/`corrected_amount`）只作为明细凭据展示
（`corrected`、`correction_count`），从不参与求和。未复制任何分包成本状态机，
确认、更正、取消全部复用成本模块既有接口。

## 五、月度趋势与预警结果

- 趋势：`subcontract_cost` 按 `spent_on` 归入自然月，`actual_cost = material + labor + subcontract`；
  区间外金额单列 `outside_range_subcontract_cost`；空月份返回 0.00；月末 `2026-03-31` 只归 3 月、
  月初 `2026-04-01` 只归 4 月（测试已覆盖）。
- 预算执行对比：`actual_cost_total` 含分包费，`subcontract_actual_cost` 单列；超预算金额、执行率、
  预算剩余随之更新（如预算 2000、分包费 2500 → 执行率 125.00%、超预算 500.00）。
- 预警：接近预算（≥80% 且 ≤100%）与超预算（>100%）由含分包费的综合实际成本判断；
  新增 `unallocated_subcontract_cost`（warning）提示未归属 WBS 的已确认分包费，不影响金额。
  草稿或已取消分包支出不触发任何预警。

## 六、WBS 明确关联与未分配成本处理

- 已核实 `Expense` **没有任何 WBS 关联字段**，成本支出与 WBS 任务之间不存在可靠关联。
- 按任务约束“如果现有数据结构无法可靠表达 WBS 归属，本轮先实现项目级综合成本统计和未分配金额展示，
  不擅自增加隐式关联”：专业分包费全部计入项目级综合实际成本，并单列为
  「WBS 未分配专业分包费」（`wbs_unallocated_subcontract_cost` / `_count`），
  `wbs_allocated_subcontract_cost` 恒为 0，WBS 节点金额不变。
- 不按合同名称、付款描述、分包单位名称或成本科目推断归属；不自动生成分摊；不修改 WBS 进度。
- 跨项目边界：外部项目的 WBS 任务不会接收本项目的分包费；试图通过成本支出接口写入
  `wbs_task_id` 被 422 拒绝，支出状态与金额不被改写（测试 `test_wbs_allocation_not_inferred_and_cross_project_rejected`）。
  由于模型层不存在该字段，“跨项目 WBS 关联被拒绝”在数据层即无法表达，属如实记录的边界。

## 七、新增测试与完整回归结果

043 专项 `apps/api/tests/test_actual_cost_subcontract_043.py`（18 项，全部真实 `create_app()` + `TestClient`）：

1. `test_draft_subcontract_not_in_actual_cost` — draft 不增加综合成本、不进入趋势/明细/预警
2. `test_confirmed_subcontract_added_with_correct_categories` — 确认后增加、三类分类正确、合计 = 三类之和
3. `test_other_subjects_not_counted_as_subcontract` — 其他科目支出不计入
4. `test_subcontract_month_follows_spent_on` — 按 `spent_on` 进入正确月份
5. `test_draft_and_confirmed_split_across_reports` — draft 不进 / confirmed 进趋势、明细、预算对比
6. `test_subcontract_drives_over_budget_alert` — 超预算预警
7. `test_subcontract_drives_near_budget_alert` — 接近预算预警
8. `test_draft_subcontract_does_not_trigger_alert` — draft 不触发预警
9. `test_corrected_subcontract_counted_once` — 更正后只计更正后金额
10. `test_cancelled_subcontract_removed` — 取消后从总额与月份移除
11. `test_source_change_does_not_rewrite_cost` — 来源变更不自动改写、不重复计入
12. `test_subcontract_without_wbs_is_unallocated` — 无 WBS 关联进入项目级未分配并触发提示
13. `test_wbs_allocation_not_inferred_and_cross_project_rejected` — 不推断归属、跨项目边界
14. `test_multi_project_isolation` — 多项目隔离
15. `test_existing_sources_unaffected` — 材料、人工等既有统计不变
16. `test_empty_month_and_month_boundary` — 空月份、零金额、跨月边界
17. `test_repeated_query_read_only` — 重复查询结果一致且无写入
18. `test_project_not_found` — 项目不存在返回 404

真实执行结果：

| 验证项 | 命令 | 结果 |
| --- | --- | --- |
| 043 专项 | `pytest tests/test_actual_cost_subcontract_043.py` | 18 passed |
| 041 快照 / 集成 | `pytest tests/test_subcontract_cost_snapshot_041.py tests/test_subcontract_cost_integration_041.py` | 通过 |
| 042 生命周期 | `pytest tests/test_subcontract_cost_lifecycle_042.py` | 通过 |
| 成本 / 实际成本树、趋势、预警、月度明细、预算对比 | `pytest tests/test_cost*.py tests/test_actual_cost_*.py` | 通过 |
| 材料成本、人工费分摊 | `pytest tests/test_material_cost_*.py tests/test_labor_cost_*.py tests/test_materials.py tests/test_labor.py` | 通过 |
| 后端全量 | `pytest tests --ignore=tests/test_b1_database.py --ignore=tests/test_infra_connections.py --deselect tests/test_health.py::test_readiness_checks_real_dependencies` | **1492 passed, 1 deselected** |
| Ruff | `ruff check app tests` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 74 source files |
| 前端专项 | `vitest run tests/components/actual-cost-*.test.tsx tests/components/budget-comparison.test.tsx` | 128 passed（含新增 043 用例） |
| 前端全量 | `vitest run` | **43 files / 765 tests passed** |
| ESLint | `eslint .` | 0 error |
| TypeScript | `tsc --noEmit` | 0 error |
| Next.js build | `next build` | 成功 |

关于 042 测试的一处修改：`tests/test_subcontract_cost_lifecycle_042.py` 中原断言
`project_actual_cost == 300.00` 是 042 阶段“综合成本只含材料+人工”的旧口径；043 明确要求
确认后的专业分包费计入综合实际成本，因此该断言更新为
`project_subcontract_cost == 1000.00` 且 `project_actual_cost == 1300.00`，同时保留
“分包已确认支出不进入人工 / 材料口径”的原断言。这是口径升级的必然结果，未降低任何断言强度。

## 八、CI 运行结果

功能提交 `44af14d` 推送 `main` 后 CI 全部成功：

| Workflow | Run ID | Job | 结论 |
| --- | --- | --- | --- |
| backend-ci | 52093756595 | api-test | success |
| backend-ci | 52093756595 | worker-test | success |
| backend-ci | 52093756595 | compose-validate | success |
| frontend-ci | 52093756549 | web-check | success |

## 九、InMemory、单进程与数据库治理限制

- 全部数据保存在应用进程内存，重启即丢失；不连接业务 PostgreSQL，未执行任何 DDL/DML/upgrade/downgrade，
  未新增 ORM、migration、数据库表、索引、触发器或 RLS。
- 统计为单进程内只读聚合，多实例部署时各实例数据不一致；不具备跨实例一致性保证。
- 专业分包费依赖成本模块 `Expense.status` 与 `subject_type`，B1/B2/B3 授权状态未改变。
- 成本支出无 WBS 字段，专业分包费无法按任务归集；如需 WBS 归属，需要另行授权的数据结构变更，
  本轮明确不做。
- 041/042 的金额、日期、科目、幂等、来源快照规则与付款状态机均未修改。
