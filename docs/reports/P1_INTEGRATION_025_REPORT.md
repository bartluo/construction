# P1-INTEGRATION-025 交付报告：综合实际成本预警与异常识别

## 一、阶段结论

新增只读的**综合实际成本预警**能力，让 024 建立的综合实际成本口径
（材料实际成本净额 + 有效人工费实际成本）能够触发项目级成本预警，并单独识别
WBS 未分配成本与来源已变更人工费。

传统成本预警（`GET /projects/{id}/cost/alerts`，基于已确认成本支出与预算、科目预算、合同口径）
保持不变，两套指标在接口与界面中分开展示、互不替代。023、024 已验收的计算口径未作修改：
执行率直接复用 024 `budget_comparison()`，金额直接复用 023 综合实际成本树。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前基线 SHA | `dac63976d2a6013537cca9def63bac3bd5c19d01` |
| 功能提交 SHA | `fc05f7cf08b0f9fc8f56648518a58120ea000a32` |
| 报告提交 SHA | `755d9be165909572a56c55937ec5decf434fa31c` |
| backend-ci Run ID | `51721194537`（headSha `fc05f7c`） |
| frontend-ci Run ID | `51721194668`（headSha `fc05f7c`） |

## 三、修改文件

新增：

- `apps/api/tests/test_actual_cost_alerts.py`：后端专项测试（21 项）。
- `apps/web/src/app/(app)/cost/actual-cost-alert-panel.tsx`：综合实际成本预警面板。
- `apps/web/tests/components/actual-cost-alert.test.tsx`：前端专项测试（13 项）。

修改：

- `apps/api/app/modules/actual_cost.py`：新增 `ActualCostAlertReport` / `ActualCostAlert` /
  `BudgetStatusBreakdown` 模型与 `ActualCostService.alerts()`；复用成本模块既有阈值常量
  `NEAR_LIMIT_PERCENT`、`OVER_PERCENT` 与 `AlertLevel`。
- `apps/api/app/api/actual_cost.py`：新增 `GET /alerts`。
- `apps/web/src/lib/api-client.ts`：新增 `ActualCostAlertReport` 类型与 `getActualCostAlerts`。
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载预警面板（位于 024 预算执行对比面板之前，
  原“成本预警”区域未改动）。

未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。

## 四、API 与预警类型

`GET /api/v1/projects/{project_id}/actual-costs/alerts`（只读，无写入入口）

顶层字段：`project_id`、`currency`、`budget_status`、`budget_status_label`、
`budget_currency_mismatch`、`execution_rate`、`budget_total`、`actual_cost_total`、
`material_actual_cost`、`labor_actual_cost`、`near_limit_percent`、`over_limit_percent`、
`budget_status_breakdown`（draft / approved / closed 各状态金额与份数）、`alerts`、
`alert_count`、`highest_level`、`comparable`、`not_comparable_reason`、`rule`、`boundary`。

单条预警字段：`kind`、`level`（info / warning / danger）、`scope`（project / unallocated / source）、
`title`、`message`、`amount`、`count`、`execution_rate`、`source`。

| kind | level | 触发条件 | 说明 |
| --- | --- | --- | --- |
| `actual_cost_near_budget` | warning | 80% ≤ 执行率 ≤ 100% | 接近预算上限，`amount` 为预算剩余 |
| `actual_cost_over_budget` | danger | 执行率 > 100% | 超预算，`amount` 为超预算金额 |
| `unallocated_material_cost` | warning | 未分配材料成本 > 0 | 已计入实际成本、未归属 WBS，不自动分配 |
| `unallocated_labor_cost` | warning | 未分配有效人工费 > 0 | 已计入实际成本、未归属 WBS，不自动分配 |
| `source_changed_labor` | warning | 来源已变更记录数或金额 > 0 | 不计入有效人工费实际成本，需人工核对 |
| `budget_not_comparable` | info | 未编制 / 零预算 / 币种不一致 | 仅说明不可计算原因，不产生百分比预警 |

`highest_level` 取 danger > warning > info，无预警时为 `null`。

## 五、阈值与计算口径

- 阈值沿用现有成本模块常量：`NEAR_LIMIT_PERCENT = 80`、`OVER_PERCENT = 100`
  （`apps/api/app/modules/cost.py`），判定顺序与传统预警一致：先判超预算，再判接近预算。
  执行率恰好 100% 只产生接近预算预警，不误报超预算。
- 执行率来自 024 `budget_comparison().execution_rate`（Decimal，两位小数 ROUND_HALF_UP，
  = 综合实际成本 / 预算总额 × 100%），后端计算，前端不重算。
- 预算总额 = `CostRepository.summary().budget_total`（与 024 完全一致，含全部登记状态）。
  本阶段未改变该口径，仅通过 `budget_status_breakdown` 分别披露 draft / approved / closed
  的金额与份数，避免把草稿预算误读为已批准预算；未改为“仅 approved”口径。
- 未编制 / 零预算 / 币种不一致时 `execution_rate = null`、`comparable = false`，
  只返回 `budget_not_comparable`，不产生虚假的接近预算或超预算预警。
- 综合实际成本 = 材料实际成本净额（已扣 018/019 冲正）+ 有效人工费实际成本；
  `source_changed` 人工费不计入；WBS 未分配但有效的成本仍计入总额；不对 WBS 节点求和。
  合同金额、采购金额、工资台账金额、成本支出金额均不重复计入综合实际成本。

## 六、测试命令与真实结果

后端（`apps/api`）：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 本阶段专项 | `pytest tests/test_actual_cost_alerts.py -q` | `21 passed` |
| 相关回归（025/024/023/021/022） | `pytest tests/test_actual_cost_alerts.py tests/test_budget_comparison.py tests/test_actual_cost_tree.py tests/test_labor_cost_tree.py tests/test_labor_cost_allocation.py -q` | `108 passed` |
| 后端全量 | `pytest -q` | `1202 passed, 2 warnings in 227.76s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |

后端专项覆盖（真实 FastAPI TestClient + InMemory Repository，未 mock 服务）：

1. 执行率 79%：无临界预警；2. 恰好 80%：接近预算 warning；3. 80%~100%（99.99%）：接近预算；
4. 恰好 100%：不误报超预算；5. 120%：超预算 danger 且金额正确；6. 无预算：仅不可计算说明；
7. 零预算：仅不可计算说明；8. 币种不一致：不产生百分比预警；9. 未分配材料独立预警（金额 / 条数 / 已计入总额）；
10. 未分配人工费独立预警；11. 来源已变更人工费预警；12. 来源已变更不计入有效实际成本；
13. 多种预警并存（含超预算 + 未分配，highest_level = danger）；14. 预算状态组成统计准确且
budget_total 与 024 一致；15. 修改预算后预警即时变化（接近 → 超预算）；16. 材料冲正后按净额判定；
17. 项目隔离；18. GET 无写入副作用、重复查询一致、POST/DELETE 405、不污染传统成本预警；
19. 不存在项目 404。

前端（`apps/web`）：

| 检查 | 结果 |
| --- | --- |
| 本阶段专项 `vitest run tests/components/actual-cost-alert.test.tsx` | `13 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `39 files / 532 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | 构建成功，27/27 静态页 |

前端专项覆盖：接近预算 warning、超预算 danger、未分配材料、未分配人工费、来源已变更、
多种预警同时展示、无预警空状态、不可计算状态（执行率为 “—”，不出现 0.00%）、
预算状态组成展示、项目切换清空、加载 / 错误 / 重试、预算事件刷新、材料成本事件刷新、
人工费分摊事件刷新（其他项目事件忽略）。

## 七、CI 真实结果

| 工作流 | Run ID | Job | 状态 |
| --- | --- | --- | --- |
| backend-ci | `51721194537` | api-test | success |
| backend-ci | `51721194537` | worker-test | success |
| backend-ci | `51721194537` | compose-validate | success |
| frontend-ci | `51721194668` | web-check | success |

以上 Run 的 `headSha` 均为功能提交 `fc05f7cf08b0f9fc8f56648518a58120ea000a32`。

## 八、数据库与治理边界

- 继续使用 InMemory Repository，数据仅保存在进程内存，重启后丢失。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未连接本地、共享或生产业务数据库。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、测试通过或 CI 全绿不构成数据库实施授权。
- 预警接口只读：不创建、修改或删除预算、成本支出、材料归集、冲正或人工费分摊记录；
  不自动分配未归属 WBS 的成本；不把来源已变更金额重新计入实际成本；不做币种换算。
- 023、024 已验收的计算口径未修改。

## 九、已知限制

1. 预算总额沿用 024 口径，包含草稿状态预算；本阶段只通过状态组成披露 draft / approved / closed，
   未提供“仅已批准预算”的预警口径，如需该口径须先由成本模块建立预算状态统计规则。
2. 未分配成本预警依赖 023 树中“未归属本项目 WBS”的判定；人工费未分配场景在正常写入路径下
   较难出现，测试通过受控测试替身构造，属于防御性识别。
3. 币种不一致同样只能防御性检测（正常写入会被 `_ensure_budget_currency` 阻止）。
4. 预警基于“综合实际成本”口径，与传统成本预警的“已确认成本支出”口径并存，两者阈值相同但金额
   口径不同，不得相加或互相替代。
5. 前端只展示后端返回的预警与金额，不计算阈值、不累计成本。
