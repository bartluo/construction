# P1-INTEGRATION-020 交付报告：劳务工资台账与人工费成本联动

## 一、基线与提交

| 项目 | 值 |
| --- | --- |
| 仓库 / 分支 | `https://github.com/bartluo/construction.git` / `main` |
| 实施前 HEAD（唯一基线） | `25be2e3e3a545328361cd0682352af508690499e` |
| 功能提交 SHA | `3c9d8a14cce55b2959a02b7f5a2b14b27e9327cc` |
| 报告提交 SHA | `b960d524ce3940198956ef9de771cfa6b108fa6f`（报告独立提交，位于功能提交之后） |
| 推送结果 | `25be2e3..3c9d8a1  main -> main` |

## 二、修改文件清单

新增：

- `apps/api/app/modules/labor_cost.py`：工资转人工费成本转换仓储与查询服务
- `apps/api/app/api/labor_cost.py`：转换预览 / 单条预览 / 转换记录列表 / 单条转换
- `apps/api/tests/test_labor_cost_integration.py`：后端专项测试 25 项
- `apps/web/src/app/(app)/cost/labor-cost-panel.tsx`：成本工作台「劳务工资转成本」面板
- `apps/web/tests/components/labor-cost-panel.test.tsx`：前端专项测试 9 项

修改：

- `apps/api/app/main.py`：注册 `labor_cost_router`，装配 `labor_cost_conversion_repository` 与 `labor_cost_service`
- `apps/web/src/lib/api-client.ts`：新增劳务工资转成本类型与 `getLaborCostPreview` / `getLaborCostWagePreview` / `createLaborCostConversion`
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载面板并监听 `labor-cost-conversions-updated` 刷新成本汇总

未修改工资与成本既有业务规则；未新增 ORM、Alembic、数据库表或字段。

## 三、工资状态准入规则

以 `apps/api/app/modules/labor.py` 的 `_WAGE_TRANSITIONS` 与 `WageStatus` 为准：

| 工资状态 | 是否可转换 | 依据 |
| --- | --- | --- |
| `confirmed` 已确认 | 允许 | 审核已确认，形成人工成本事实 |
| `pending_payment` 待支付 | 允许 | 金额已确认，仅支付流程未完成 |
| `paid` 已支付 | 允许 | 已完成支付 |
| `draft` 草稿 | 拒绝 | 金额未审核 |
| `pending_confirm` 待确认 | 拒绝 | 未完成审核 |
| `cancelled` 已取消 | 拒绝 | 已作废 |

除状态外还要求：应发工资 `gross_amount > 0.00`；项目存在启用的人工费科目；同一工资记录未转换过。

## 四、金额与日期口径

**金额**：人工费成本金额 = 工资记录 `gross_amount`（应发 = 基础 + 加班 + 奖金，劳务模块内已按 `ROUND_HALF_UP` 保留两位小数），**不使用** `net_amount`（实发 = 应发 − 扣款）。转换记录同时保存 `net_amount_snapshot`、`deduction_snapshot` 仅供追溯，不参与成本金额。

**日期**：`spent_on` = 工资月份最后一个自然日（`month_last_day`）：`2026-02 → 2026-02-28`、`2024-02 → 2024-02-29`、`2026-04 → 2026-04-30`。项目内原本没有“工资月份 → 成本归属日期”的既有口径，因此按任务约定采用月末归属日，并在 API 响应的 `date_rule` 与前端面板中展示说明。

**科目**：只关联项目现有 `subject_type == "labor"` 且启用的科目，按 (层级, 科目编码) 取第一条。不存在时返回 422 并给出明确原因；科目全部停用时返回 422；绝不新建科目，也绝不回退到劳务分包费等其他科目。

## 五、幂等与并发机制

- 唯一性：以 (项目, 工资记录) 为业务唯一键，同一工资只允许成功转换一次；第二次返回 409。
- request_id 幂等：同项目下 `request_id` 绑定请求指纹 `(wage_id, note)`；同 `request_id` 且参数一致返回原结果（`idempotent_replay=true`）；参数不一致返回 422。
- 并发：`convert()` 在 `InMemoryLaborCostConversionRepository` 的单把 `RLock` 内完成 request_id 判断、工资唯一性判断、状态校验、成本支出创建与关联记录追加；关联写入失败时回滚刚创建的成本支出（`delete_expense`），不留半条关联。
- 锁序固定为 项目 → 劳务 → 成本，转换仓储不反向调用劳务仓储写入，避免锁环。

## 六、来源快照与修正检测

转换时保存工资月份、人员、班组、劳务公司、`gross_amount`、工资状态等快照，并计算 `source_fingerprint`（对上述字段做规范化 JSON 的 SHA-256）。

查询时按工资当前状态重算指纹：

- 不一致 → 预览状态 `source_changed`，原因明确提示“工资记录在转换后已被修正，已生成的成本支出不会被自动改写，请通过成本更正流程处理差异”；
- 已转换且来源已变更时再次发起转换 → 409，不生成第二条支出；
- 已生成成本支出与历史快照均不被改写；工资原始记录不被转换修改（测试逐字段比对 `status`、`gross_amount`、`net_amount`、`deduction`、`corrections`、`status_events`、`updated_at`、`paid_date`）。

## 七、前端交互

成本工作台新增「劳务工资转成本」面板：工资月份 / 班组 / 工资状态筛选，待转换列表（工资编号、人员、劳务公司/班组、月份、工资状态、应发工资、预计人工费成本、归属日期、转换状态、成本支出编号），单条转换预览 + 二次确认（明确“生成的是草稿，不代表付款，不会自动确认，也不会生成付款或支付记录”），转换中禁用重复操作，失败后重试复用同一 `request_id`，成功后发出 `labor-cost-conversions-updated` 事件刷新成本汇总，项目切换清空筛选、选择、预览与错误状态，并展示来源已变更 / 不可转换 / 已转换状态。前端不对人数或考勤数量做任何成本折算。

## 八、测试实际结果（本地）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端专项 | `pytest tests/test_labor_cost_integration.py` | 25 passed |
| 后端全量 | `pytest -o addopts="" --tb=line -q` | 1094 passed, 2 warnings |
| Ruff | `python -m ruff check .` | All checks passed |
| Mypy | `python -m mypy app` | Success: no issues found in 67 source files |
| 前端专项 | `vitest run tests/components/labor-cost-panel.test.tsx` | 9 passed |
| 前端全量 | `vitest run --no-file-parallelism` | 34 files / 476 tests passed |
| ESLint | `eslint .` | 通过（exit 0） |
| TypeScript | `tsc --noEmit` | 通过（exit 0） |
| Next.js build | `next build` | 通过（exit 0） |

后端专项覆盖：confirmed / pending_payment / paid 允许；draft / pending_confirm / cancelled 拒绝；金额取 `gross_amount` 而非 `net_amount`；月末日期规则（含闰年与非法月份 422）；关联现有人工费科目且科目数不变；无人工费科目明确失败且不错误关联；科目停用失败；重复转换只生成一条支出；同 `request_id` 重放返回原结果；同 `request_id` 参数不一致拒绝；并发同 `request_id` 8 路仅一条支出；并发不同 `request_id` 8 路仅一次成功、7 次 409；不同工资独立转换；跨项目转换 404 且不串用科目；生成后保持 `draft` 且汇总仅在确认后计入已确认实际支出；工资修正后 `source_changed` 且支出与快照不被改写；工资原始记录未被转换修改；预览筛选与脱敏（不返回身份证号、手机号）。

前端覆盖：列表展示与金额/日期/科目、三筛选联动查询、二次确认文案、转换成功提示与刷新事件、失败复用 `request_id` 重试、转换中禁用重复提交、项目切换清空筛选/选择/预览/错误并只展示新项目记录、来源已变更/已转换/不可转换禁用入口、缺少人工费科目提示。

## 九、GitHub Actions 真实结果

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51580992238` | compose-validate | success |
| backend-ci | `51580992238` | worker-test | success |
| backend-ci | `51580992238` | api-test | success |
| frontend-ci | `51580992314` | web-check | success |

以上为 `headSha = 3c9d8a14cce55b2959a02b7f5a2b14b27e9327cc` 的真实远程运行结果；本报告未把本地测试冒充远程 CI。

## 十、InMemory 与数据库治理边界

- 工资台账、成本科目/支出与转换关联记录全部保存在应用进程内存，**服务重启即丢失**，不构成持久化能力。
- 未新增 ORM、Alembic migration、数据库表或字段；未连接本地、共享或生产业务数据库执行任何写操作。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；未虚构身份、审批、授权或签名。
- 未自动确认成本支出、未支付工资或生成付款记录、未生成 WBS 分摊金额、未按人员/班组/施工日志人数推断 WBS 成本。

## 十一、遗留与后续

- 工资修正后的成本差异处理（成本更正流程）不在本阶段范围，本阶段只做检测、标记与阻止静默覆盖，为后续流程保留追溯依据。
- 同一项目存在多条启用人工费科目时，按 (层级, 编码) 取第一条，属保守规则；如需人工指定科目，应在后续阶段明确业务口径。
