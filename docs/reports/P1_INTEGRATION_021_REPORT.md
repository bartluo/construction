# P1-INTEGRATION-021 交付报告：人工费成本支出与 WBS 施工任务成本分摊

## 一、基线与提交

| 项目 | 值 |
| --- | --- |
| 仓库 / 分支 | `https://github.com/bartluo/construction.git` / `main` |
| 实施前 HEAD（唯一基线） | `61bfd29d98b9fd895dd0cadc0bee59d0298b5d75` |
| 功能提交 SHA | `4c818434ee97a77218453bb833483d1c2da4215b` |
| 报告提交 SHA | `14c3113d80aa7f0861579eb06b490abeec24bbf2`（报告独立提交，位于功能提交之后） |
| 推送结果 | `61bfd29..4c81843  main -> main` |
| FIX-01 功能提交 SHA | `74a0049c7689411699d43ba44a79e6753ef34069`（详见第十二节） |
| FIX-01 报告提交 SHA | `4e9551dd22f4fa26d5cb572542a5fa7ef43b7a98`（报告独立提交，位于修复提交之后） |

## 二、修改文件清单

新增：

- `apps/api/app/modules/labor_cost_allocation.py`：人工费 WBS 分摊仓储与查询服务
- `apps/api/app/api/labor_cost_allocation.py`：可分摊支出、支出分摊情况、WBS 任务明细、项目汇总、分摊记录创建/查询
- `apps/api/tests/test_labor_cost_allocation.py`：后端专项测试 24 项
- `apps/web/src/app/(app)/cost/labor-allocation-panel.tsx`：人工费 WBS 分摊面板
- `apps/web/src/app/(app)/cost/wbs-labor-cost-panel.tsx`：WBS 任务人工费实际成本来源明细面板
- `apps/web/tests/components/labor-allocation-panel.test.tsx`：前端专项测试 11 项

修改：

- `apps/api/app/main.py`：注册分摊路由并装配 `labor_cost_allocation_repository` / `labor_cost_allocation_service`
- `apps/api/app/modules/labor_cost.py`：仅新增只读方法 `get_by_expense`，供下游追溯工资来源；020 既有规则未改动
- `apps/web/src/lib/api-client.ts`：新增分摊相关类型与 `listLaborAllocationExpenses` / `getLaborAllocationExpense` / `getWbsLaborCost` / `getLaborAllocationSummary` / `createLaborAllocation`
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载两个新面板并监听 `labor-cost-allocations-updated` 刷新成本汇总

未新增 ORM、Alembic migration、数据库表或字段；未改动材料成本分摊模块、WBS 计划数据与工资原始记录。

## 三、准入规则

| 条件 | 结果 | 依据 |
| --- | --- | --- |
| 支出 `status == "confirmed"` | 允许 | 只有确认后的支出形成实际成本 |
| 支出 `status == "draft"` | 拒绝 422 | 草稿未确认 |
| 支出 `status == "cancelled"` | 拒绝 422 | 已取消 |
| 支出不存在 / 跨项目 | 拒绝 404 | 项目隔离 |
| 科目 `subject_type != "labor"` | 拒绝 422，且不进入人工费分摊支出列表 | 仅人工费科目进入本流程 |
| WBS 任务不存在 / 跨项目 | 拒绝 404 | 项目隔离 |
| WBS 任务 `completed` | 拒绝 422 | 已完成任务不再承接新成本 |
| WBS 任务 `not_started` / `in_progress` / `paused` | 允许 | 与现有 `wbs.STATUS_LABELS` 一致 |

金额只由用户逐条显式填写；不按人数、考勤、工时或工程量推算。

## 四、金额与汇总口径

- Decimal 计算，两位小数 ROUND_HALF_UP（`10.005 → 10.01`、`10.004 → 10.00`）；单笔分摊必须 `> 0.00`。
- 上限校验以**累计已分摊金额**为准：`本次金额 ≤ 支出已确认金额 − 已分摊金额`；上限取支出当前 `amount`（含成本更正后的金额）。
- 汇总区分四个口径：支出金额 `expense_amount`、已分摊金额 `allocated_amount`、剩余可分摊 `remaining_amount`、WBS 任务人工费实际成本 `actual_labor_cost`。
- 项目汇总：`confirmed_labor_expense_amount`（可分摊人工费支出合计）、`allocated_amount`、`unallocated_amount`、`allocation_count`；任务只统计自己的分摊金额，不重复计入项目总额。
- 分摊不改变成本工作台的已确认实际支出（测试校验 `confirmed_expense_total` 仍等于支出金额）。

## 五、幂等与并发

- 幂等身份 = (project_id, expense_id, request_id)，请求指纹 `(expense_id, wbs_task_id, amount, note)`。
- 同 request_id 同参数 → 返回原记录（`idempotent_replay=true`）；同 request_id 不同参数 → 422 拒绝。
- `allocate()` 在分摊仓储单把 `RLock` 内完成：request_id 判定 → 支出/科目/任务准入 → 累计金额校验 → 记录追加，失败不留下半条记录。
- 锁顺序固定为：分摊仓储 RLock → 成本仓储锁 → WBS 仓储锁（均为本仓储锁内的同步只读调用，无反向回调），因此不存在跨仓储锁环。
- 并发测试：8 路并发相同 request_id 仅 1 条记录；8 路并发不同 request_id 提交 300 元（上限 1000 元）时恰好 3 条成功、5 条被拒，累计 900 元不超上限。

## 六、追溯与来源变更检测

- 分摊记录保存：记录 ID、项目、支出 ID/编号/金额、科目 ID/编码/名称、WBS 任务 ID/编码/名称快照、金额、request_id、说明、创建时间。
- 若该支出来自 P1-INTEGRATION-020 的工资转换，额外保留 `labor_conversion_id`、`wage_id`、`wage_code` 快照。
- 查询时按上游当前状态重算来源指纹（支出金额、科目、状态、工资转换关联与转换来源指纹）：
  - 支出金额被更正、支出不再确认、工资转换来源变化，或工资记录在转换后被修正 → 标记 `source_changed` 并给出明确原因；
  - 已生成记录不被改写、不被删除，也不自动重算；
  - `source_changed` 的记录暂不计入 WBS 任务人工费实际成本，保留追溯依据供后续成本调整流程处理。
- 记录不可修改或删除，只追加。

## 七、前端交互

- 「人工费 WBS 分摊」面板：已确认人工费支出列表（支出金额 / 已分摊 / 剩余可分摊 / 分摊状态 / 工资来源），草稿等不可分摊支出禁用入口并展示原因；选择支出后逐行选择 WBS 任务（已完成任务不出现在可选项中）、手动填写金额与说明，实时显示分摊合计与剩余余额；超额、零/负数、超过两位小数、同一任务重复填写均阻止提交；提交前二次确认（明确“分摊记录不可修改、不代表付款、剩余余额不会被自动分配”）；失败后复用同一 request_id 重试；成功后刷新支出分摊状态并发出 `labor-cost-allocations-updated` 刷新成本汇总；项目切换清空选择、录入明细与错误状态；展示每笔支出的分摊历史与来源状态。
- 「WBS 任务人工费实际成本」面板：展示已确认人工费支出、已分摊、未分摊余额、分摊记录数，以及每个 WBS 任务的人工费实际成本与来源明细（含工资编号，来源已变更单独标记）。

## 八、测试实际结果（本地）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端专项 | `pytest tests/test_labor_cost_allocation.py` | 24 passed |
| 后端全量 | `pytest -o addopts="" --tb=line -q` | 1118 passed, 2 warnings |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 69 source files |
| 前端专项 | `vitest run tests/components/labor-allocation-panel.test.tsx` | 11 passed |
| 前端全量 | `vitest run --no-file-parallelism` | 35 files / 487 tests passed |
| ESLint | `eslint .` | exit 0 |
| TypeScript | `tsc --noEmit` | exit 0 |
| Next.js build | `next build` | exit 0 |

后端专项覆盖：已确认人工费支出允许分摊；草稿拒绝；非人工费科目拒绝且不进入列表；不存在支出/任务 404；已完成任务拒绝；跨项目拒绝；精度 ROUND_HALF_UP（10.005/10.004）；0 与负数拒绝；单笔超限拒绝；多次累计上限与全部分摊状态；并发上限；同 request_id 幂等与参数冲突；并发同 request_id 单条；多任务金额正确；WBS 与项目汇总正确；成本汇总不受分摊影响；支出分摊历史；工资转换来源追溯（转换 ID / 工资 ID / 编号）；支出金额更正与工资修正均检测 `source_changed` 且不计入任务成本；原支出、工资、WBS 任务字段未被修改；失败不留记录。

前端覆盖：已确认支出列表与金额口径、草稿不可分摊、多任务录入、实时合计、超额/零/精度/重复任务阻止提交、二次确认文案、成功刷新与事件、失败复用 request_id、项目切换清理、分摊历史与来源状态、WBS 任务人工费汇总展示。

## 九、GitHub Actions 真实结果

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51586458050` | compose-validate | success |
| backend-ci | `51586458050` | worker-test | success |
| backend-ci | `51586458050` | api-test | success |
| frontend-ci | `51586457989` | web-check | success |

以上为 `headSha = 4c818434ee97a77218453bb833483d1c2da4215b` 的真实远程运行结果；本报告未把本地测试冒充远程 CI。

## 十、InMemory 与治理边界

- 分摊记录与全部上下游数据保存在应用进程内存，**服务重启即丢失**，不构成持久化能力。
- 未新增 ORM、Alembic migration、数据库表或字段；未连接本地、共享或生产业务数据库执行写操作。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；未虚构身份、审批、授权或签名。
- 未自动确认成本支出、未自动将未分摊余额分配给 WBS 任务、未触发工资支付、未按人数或考勤推断成本。

## 十一、未实现事项与保守取舍

1. 未实现分摊记录的更正、撤销或删除（本阶段要求“不得被静默覆盖或修改”），差额处理留给后续成本调整阶段。
2. 来源已变更的分摊记录**不计入** WBS 任务人工费实际成本（保守处理：不把已失效来源金额计入实际成本），记录本身保留并在界面与 API 明确标记，供人工处理。
3. 一笔支出分摊到多个任务通过“一次提交多行、每行独立 request_id 顺序提交”实现（见第十二节 FIX-01）；每行对应一条独立分摊记录，单行失败时已成功的行保留（记录只追加），界面明确提示部分成功并以各行原 request_id 仅重试失败行。
4. 已完成 WBS 任务不再承接新成本；如后续需要向已完成任务补记成本，需负责人明确业务口径。
5. 未提供按任务树向上汇总（父任务汇总子任务人工费）能力，任务成本仅统计直接分摊到该任务的记录。

## 十二、FIX-01：修复多任务分摊 request_id 冲突

### 12.1 问题与原因

修复前 `submit()` 对整批每行都使用同一个 `request_id`，而后端幂等身份为 `(project_id, expense_id, request_id)`、请求指纹为 `(expense_id, wbs_task_id, amount, note)`，因此同一批次第二行必然触发“request_id 已存在但请求参数不同”而被拒绝；失败重试又重提整批，第一行幂等返回、第二行仍冲突，批次永远无法完成。

### 12.2 修复内容（仅前端批次调度，后端规则未放宽）

- `PendingSubmit` 改为携带 `lines: BatchLine[]`，每行在二次确认时一次性生成并保存独立 UUID（`newRequestId()`），并与该行绑定；未使用任务 ID、数组下标等不稳定字段作为幂等 ID。
- 重试时不重新生成任何请求 ID：`payload.results` 记录每行 `requestId / taskId / amount / status / taskCode / message`，重试只提交 `status === "failed"` 的行并复用其原 UUID；已成功行不再提交，后端也不会被重复调用。
- 部分成功时保留批次与已成功行，错误提示明确写出失败行数、已成功行数、成功任务与每个失败行的任务名及原因，并说明可再次确认仅重试失败行；只有全部行成功才显示完整成功提示（幂等重试且无新记录时补充说明“未重复创建记录”）。
- 二次确认在重试场景只列出待重试行数与金额合计，并提示“已成功的 N 行不会重复创建”。
- 项目切换时 `projectId` 的 effect 仍清空 `confirming / pending / actionError / notice`，旧批次及其 request_id 状态随之丢弃。
- 后端 `labor_cost_allocation.py` 未做任何修改：幂等身份、指纹冲突拒绝、Decimal 金额、RLock 内累计上限、来源变化检测、记录只追加均保持原样。

### 12.3 新增测试

后端（`tests/test_labor_cost_allocation.py`，新增 1 项）：

- `test_batch_lines_with_distinct_request_ids`：同一支出不同任务用各自 request_id 独立成功；失败行（跨项目任务 404）不留记录；用原 request_id 与正确任务重试成功；同 request_id 改金额仍被指纹校验拒绝；已成功行以原 request_id 幂等返回原记录，最终记录数恰为 2，已分摊 4500.50 / 剩余 5499.50。

前端（`tests/components/labor-allocation-panel.test.tsx`，新增 6 项，均真实模拟 API 成功/失败/重试顺序）：

1. 一次提交两个不同任务，两次请求 request_id 不同、金额分别为 3000 / 1500.50，成功提示列出 `1.1、1.2`，且 request_id 不含任务 ID。
2. 第二条失败时显示“批次部分成功”，写明已成功 1/2 行、成功任务 1.1、失败行 1.2 模板工程，且不出现完整成功提示；确认框只列 1 条、合计 1,500.50 元。
3. 重试只提交失败行并复用其原 request_id，成功后显示完整成功提示；调用总数为 3，request_id 集合大小仍为 2。
4. 模拟后端幂等表：失败行以原 request_id 重试成功，已成功行由后端幂等返回原记录，幂等表内始终 2 条记录。
5. 重试后失败行仍失败时显示“重试后仍有 1 行失败”，不显示完整成功提示，且已成功行未被再次提交（任务序列为 t1、t2、t2）。
6. 项目切换后旧批次错误提示与确认框清空，新项目提交使用新 request_id，不复用旧批次。

### 12.4 回归结果（本地实测）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端专项 | `pytest tests/test_labor_cost_allocation.py` | 25 passed |
| 后端全量 | `pytest -o addopts="" --tb=line -q` | 1119 passed, 2 warnings |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 69 source files |
| 前端专项 | `vitest run tests/components/labor-allocation-panel.test.tsx` | 17 passed |
| 前端全量 | `vitest run --no-file-parallelism` | 35 files / 493 tests passed |
| ESLint | `eslint .` | exit 0 |
| TypeScript | `tsc --noEmit` | exit 0 |
| Next.js build | `next build` | exit 0 |

### 12.5 提交与远程 CI

| 项目 | 值 |
| --- | --- |
| 修复前基线 | `1360cc027a4603bc228d49199d028d21b66663dc` |
| FIX-01 功能提交 SHA | `74a0049c7689411699d43ba44a79e6753ef34069` |
| 推送结果 | `1360cc0..74a0049  main -> main` |
| 修改文件 | `apps/web/src/app/(app)/cost/labor-allocation-panel.tsx`、`apps/web/tests/components/labor-allocation-panel.test.tsx`、`apps/api/tests/test_labor_cost_allocation.py` |

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51590326827` | compose-validate | success |
| backend-ci | `51590326827` | worker-test | success |
| backend-ci | `51590326827` | api-test | success |
| frontend-ci | `51590326795` | web-check | success |

以上为 `headSha = 74a0049c7689411699d43ba44a79e6753ef34069` 的真实远程运行结果；第十二节其余数据均为本地实测，未冒充远程 CI。

### 12.6 边界说明

FIX-01 未改变 InMemory 边界与治理状态：未新增 ORM、migration、表或字段，未执行业务数据库写操作；批次行级部分成功属于既有“记录只追加”设计的必然结果，已成功行不会被撤销。
