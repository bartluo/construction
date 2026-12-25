# P1-INTEGRATION-024 交付报告：项目预算与综合实际成本执行对比

## 一、阶段结论

新增只读的**项目预算与综合实际成本执行对比**，让项目负责人在成本工作台同时查看预算总额、
综合实际成本总额、预算剩余 / 超预算金额、预算执行率，以及材料与人工费构成，并对未编制预算、
预算为零、币种不一致、超预算给出明确状态。本阶段只做项目级对比，未构造 WBS 节点预算分配。

实际成本直接复用 P1-INTEGRATION-023 综合实际成本服务，未重算材料或人工费成本；
预算直接复用现有成本模块项目汇总口径，未重写预算统计算法。未修改 018—023 的既有业务规则。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前基线 SHA | `fe4630056d266e6e33fdf4bfe7d6453ec2463d47` |
| 功能提交 SHA | `96cbcce3376b88cbafc1009fd49a2676a0f36d60` |
| 报告提交 SHA | `5544d7120a8b20ce3a42a33050f24b7ec4e993b7` |
| backend-ci Run ID | `51717712511`（headSha `96cbcce`） |
| frontend-ci Run ID | `51717712518`（headSha `96cbcce`） |

## 三、修改文件

新增：

- `apps/api/tests/test_budget_comparison.py`：后端专项测试（19 项）。
- `apps/web/src/app/(app)/cost/budget-comparison-panel.tsx`：预算执行对比面板。
- `apps/web/tests/components/budget-comparison.test.tsx`：前端专项测试（10 项）。

修改：

- `apps/api/app/modules/actual_cost.py`：新增 `BudgetComparison` 模型与
  `ActualCostService.budget_comparison()`；构造参数新增 `costs`（预算来源）。
- `apps/api/app/api/actual_cost.py`：新增 `GET /budget-comparison`。
- `apps/api/app/main.py`：装配时注入 `app.state.cost_repository`。
- `apps/web/src/lib/api-client.ts`：新增 `BudgetComparison` 类型与 `getBudgetComparison`。
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载对比面板；保存预算成功后派发
  `budgets-updated` 事件。

未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。

## 四、API 与字段

`GET /api/v1/projects/{project_id}/actual-costs/budget-comparison`（只读，无写入入口）

| 字段 | 含义 |
| --- | --- |
| `project_id` | 项目 ID |
| `currency` | 预算币种（单一币种；多币种时为成本模块汇总币种） |
| `budget_status` | `no_budget` / `zero_budget` / `under_budget` / `on_budget` / `over_budget` |
| `budget_status_label` | 中文状态标签（币种不一致时为“预算币种不一致，无法计算执行率”） |
| `budget_total` | 预算总额（复用 `CostRepository.summary().budget_total`） |
| `budget_count` | 已登记预算份数 |
| `actual_cost_total` | 综合实际成本总额（来自 023 `project_actual_cost`） |
| `material_actual_cost` | 材料实际成本净额（来自 023） |
| `labor_actual_cost` | 有效人工费实际成本（来自 023） |
| `remaining_budget` | 预算剩余；预算为零 / 未编制 / 币种不一致时为 `null` |
| `over_budget_amount` | 超预算金额 = max(实际 − 预算, 0)；无有效预算时为 `null` |
| `execution_rate` | 执行率（%）；无有效预算或币种不一致时为 `null`，不伪造 0% |
| `budget_currency_mismatch` | 预算币种是否不一致 |
| `budget_currencies` | 项目中出现的全部预算币种 |
| `wbs_unallocated_material_cost` | WBS 未分配材料实际成本（已计入实际成本总额） |
| `wbs_unallocated_labor_cost` | WBS 未分配有效人工费（已计入实际成本总额） |
| `source_changed_labor_amount` | 来源已变更人工费金额（不计入实际成本） |
| `comparison_rule` / `boundary` | 口径与边界说明 |

## 五、预算统计口径及其依据

- 预算总额 = `CostRepository.summary(project_id).budget_total`，即
  `Σ 该项目全部已登记预算 total_amount`（`apps/api/app/modules/cost.py` 的 `summary()` 实现），
  与成本工作台“预算总额”一致。依据：不自行推断多份预算的合并方式，直接复用既有汇总规则。
- **现有汇总口径包含全部状态（含 `draft`）预算**。为遵守“不把草稿预算冒充已批准预算”的约束，
  接口未新增“仅已批准预算”的独立口径，也未把草稿金额改写为已批准金额；草稿预算按现有汇总
  规则计入，并在报告与本说明中明确标注这一限制（见第十一节）。`budget_count` 同时返回份数，
  便于界面与报告核对。
- 币种：遵循现有规则“同一项目只允许一种预算币种”，`_ensure_budget_currency` 阻止混合币种写入。
  接口额外对历史 / 异常数据做防御：若检测到多币种，返回 `budget_currency_mismatch=true`，
  `execution_rate` / `remaining_budget` / `over_budget_amount` 均为 `null`，不做汇率换算。
- 合同金额、采购金额、成本支出金额均未作为预算来源。

## 六、实际成本口径

- 实际成本只来自 023 `ActualCostService.wbs_tree()`：`project_actual_cost`、
  `project_material_cost`、`project_labor_cost`，未重算任何成本。
- `项目综合实际成本 = 材料实际成本净额（已扣 018/019 冲正） + 有效人工费实际成本`。
- `source_changed=true` 的人工费不计入实际成本（仅在 `source_changed_labor_amount` 中统计）。
- WBS 未分配但有效的材料成本、人工费仍保留在项目实际成本总额中。
- 不对 WBS 节点 `total_actual_cost` 求和。
- 执行率 / 剩余 / 超预算使用 Decimal 计算，两位小数 `ROUND_HALF_UP`。

## 七、测试命令与真实结果

后端（`apps/api`）：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 本阶段专项 | `pytest tests/test_budget_comparison.py -q` | `19 passed` |
| 相关回归（023 树 / 022 树 / 018 材料归集 / 024） | `pytest tests/test_budget_comparison.py tests/test_actual_cost_tree.py tests/test_labor_cost_tree.py tests/test_material_cost_allocation.py -q` | `80 passed` |
| 后端全量 | `pytest -q` | `1181 passed, 2 warnings in 251.55s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |

> 说明：后端全量曾有一次运行出现 3 failed / 14 errors，错误信息为
> `Multiple connection attempts failed`（外部连接类环境问题）；随后两次完整重跑均为
> `1181 passed`，无失败。专项与全量结果以最后一次完整运行为准。

前端（`apps/web`）：

| 检查 | 结果 |
| --- | --- |
| 本阶段专项 `vitest run tests/components/budget-comparison.test.tsx` | `10 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `38 files / 519 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | 构建成功 |

后端专项测试覆盖：有预算无实际成本、仅有材料、仅有人工费、材料与人工费并存、低于 / 等于 /
超过预算、无预算、零预算、草稿预算按现有汇总口径、多份预算按现有汇总规则、币种不一致拒绝计算、
材料冲正后净额、来源已变更人工费不计入、WBS 未分配材料进入实际成本、WBS 未分配人工费进入实际成本、
项目隔离、多次查询稳定且无写入副作用（POST / DELETE 均 405）、不存在项目 404。

前端专项测试覆盖：正常执行展示、材料与人工费构成、超预算提示、未编制预算（执行率显示 `—`）、
零预算、币种不一致、加载 / 错误 / 重试、项目切换清空、预算变动事件刷新、实际成本变动事件刷新
（其他项目事件忽略）。

## 八、CI 真实结果

| 工作流 | Run ID | Job | 状态 |
| --- | --- | --- | --- |
| backend-ci | `51717712511` | api-test | success |
| backend-ci | `51717712511` | worker-test | success |
| backend-ci | `51717712511` | compose-validate | success |
| frontend-ci | `51717712518` | web-check | success |

以上 Run 的 `headSha` 均为功能提交 `96cbcce3376b88cbafc1009fd49a2676a0f36d60`。

## 九、数据库与治理边界

- 继续使用 InMemory Repository，数据仅保存在进程内存，重启后丢失。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未连接本地、共享或生产业务数据库。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、测试通过或 CI 全绿不构成数据库实施授权。
- 对比接口只读：不创建、修改或删除预算、成本支出、材料归集或人工费分摊记录；
  不把科目预算映射到 WBS 节点；不做币种换算；不生成付款、发票或结算记录。

## 十、已知限制

1. 预算总额沿用现有 `summary()` 口径，包含草稿状态预算；接口未提供“仅已批准预算”的独立对比口径，
   如需该口径须由成本模块先建立明确的预算状态统计规则。
2. 科目预算（`subject_budget_total`）不参与项目级对比，也未映射到 WBS 节点。
3. 币种不一致场景只能防御性检测（正常写入路径会被 `_ensure_budget_currency` 阻止），
   测试通过受控仓储数据构造。
4. 执行率基于“综合实际成本（材料净额 + 有效人工费）”，与成本模块原有的“已确认支出 / 预算”
   执行率口径不同，两者不可互相替代或相加。
5. 前端仅展示后端返回金额，不在前端累计或推导成本。
