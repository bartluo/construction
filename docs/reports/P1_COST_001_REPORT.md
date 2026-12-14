# P1-COST-001 工程项目成本管理模块实施报告

## 1. 基线

| 项目 | 值 |
| --- | --- |
| 仓库 | `https://github.com/bartluo/construction` |
| 分支 | `main` |
| 授权开发基线 SHA | `29b40e39e269fec1b215a5573bc4cc65e853a33c` |
| 开发前远程 `origin/main`（`git fetch origin --prune` 后） | `29b40e39e269fec1b215a5573bc4cc65e853a33c`（与授权基线一致，无漂移） |
| 功能提交 SHA | `218ce3294855131702cdedaa0b74fbd715af0811` |
| 报告提交 SHA | `9c9e56c2aaedbc26ecee6ab61b974983e36d52cd` |
| 开发结束时远程 `origin/main` | `9c9e56c2aaedbc26ecee6ab61b974983e36d52cd` |

历史提交与已验收功能全部保留，未回滚、未删除。

## 2. 功能清单

> 标注 **FIX-01** 的条目为本轮 `P1-COST-001-FIX-01` 修复补充。

### 2.1 成本预算
- 新建 / 查询列表 / 详情 / 编辑预算，字段：名称、编号、项目 ID、预算总金额、币种、编制日期、说明、状态、创建与更新时间。
- 支持按项目筛选（路径本身已限定项目）与按状态筛选。
- 金额合法性校验：必须为有限非负金额，保留两位小数（`ROUND_HALF_UP`）。
- 同一项目内预算编号唯一，重复返回 409。
- **同一项目只允许一种预算币种**（FIX-01）：新建预算必须与项目现有预算币种一致；编辑时不得改成与其他预算不同的币种；项目仅一条预算时允许修改该币种；项目无预算时允许任意合法币种。币种冲突返回 422 `BUSINESS_RULE_VIOLATED`（`details[0].field = currency`），不做汇率换算。成本总览与统计统一采用该项目预算币种，项目无预算时默认 `CNY`。

### 2.2 成本科目
- 字段：科目编码、名称、科目类型、父级科目、说明、启用状态、科目预算金额。
- 内置 8 类初始科目：人工费（01 / labor）、材料费（02 / material）、机械使用费（03 / machine）、专业分包费（04 / subcontract）、劳务分包费（05 / labor_service）、措施费（06 / measure）、管理费（07 / overhead）、其他费用（08 / other），通过 `POST /subjects/seed-defaults` 初始化。
- 多级结构（`parent_id` + `level`）、树形查询、创建、编辑、启停。
- 同一项目内科目编码唯一（409）；禁止自引用与循环父子（422）；停用科目不可登记新支出（422）。
- 调整父级后对整棵受影响子树做确定性层级重算（FIX-01）：按 BFS 顺序父先子后，子节点按 `(code, id)` 排序保证结果可复现；支持根节点变为子节点、子节点移到另一根节点、多层级子树整体移动；循环拦截继续有效；层级与结构先全部算好再一次性写回，失败不留部分更新。

### 2.3 合同金额
- 字段：合同编号、名称、类型、合同单位、合同原金额、已确认变更金额、当前合同金额、签订日期、状态、备注。
- 口径：**当前合同金额 = 合同原金额 + 已确认变更金额**；未确认变更不进入当前合同金额。
- 合同变更记录：变更前金额、变更金额、变更后金额、变更日期、变更说明、是否确认、记录时间；变更后金额不得为负。
- 支持列表、详情、登记、编辑、变更记录查询与登记。

### 2.4 实际成本支出
- 字段：支出编号（自动生成 `EXP-YYYYMMDD-NNN`）、项目 ID、成本科目 ID、合同 ID（可空）、支出名称、金额、支出日期、收款单位/供应商、经办人、说明、状态。
- 状态：`draft`（草稿）、`confirmed`（已确认）、`cancelled`（已取消）。
- 新增、修改、查询、明细；按日期区间、科目、合同、状态筛选；删除未确认的错误记录；确认；取消。
- 已确认支出不得通过普通编辑修改金额（422），必须走更正机制 `POST /expenses/{id}/corrections`：保留原记录，追加更正记录（原金额、更正后金额、差额、原因、时间），并更新 `corrected_at`；更正金额与原金额相同返回 422。
- 统计只累计 `confirmed` 状态支出。
- 自动支出编号（FIX-01）：不再用记录数量推算，而是读取当日 `EXP-YYYYMMDD-` 前缀现存编号的最大序号并 +1（序号按数值比较，不按字符串）；生成与唯一性检查在同一把 `RLock` 临界区内完成；用户手工提供的编号规则不变。

### 2.5 成本归集与统计
- 项目预算总额、合同当前总金额、已确认实际支出总额、未确认支出总额、预算剩余金额、预算执行率。
- 按成本科目、按合同、按月份统计支出；各科目预算与实际支出对比（含差额与是否超支）。
- 月度统计跳过已取消支出。

### 2.6 超预算预警（后端计算、前端展示）
| 类型 `kind` | 触发条件 |
| --- | --- |
| `budget_missing` | 项目预算为 0，无法计算执行率 |
| `near_budget` | 预算执行率 ≥ 80%（`NEAR_LIMIT_PERCENT`） |
| `over_budget` | 预算执行率 > 100% |
| `subject_over_budget` | 已确认支出 > 该科目预算金额（科目预算 > 0 才判定） |
| `contract_overrun` | 某合同已确认支出 > 合同当前金额 |

## 3. 金额计算口径

- 所有金额使用 Python `Decimal`，统一 `quantize(Decimal("0.01"), ROUND_HALF_UP)`；float 输入先转 `Decimal(repr(v))` 避免二次截断；不使用浮点累计。
- 预算执行率 = 已确认实际支出总额 / 预算总额 × 100%，保留两位小数；预算总额为 0 时返回 `0.00` 且产生 `budget_missing` 预警，不抛除零异常。
- 预算剩余金额 = 预算总额 − 已确认实际支出总额（可为负，表示超支）。
- 合同当前金额 = 合同原金额 + 已确认变更金额；**合同金额与实际支出是不同业务概念，合同金额不计入实际支出统计**。
- 前端金额字段统一以字符串传输并保留两位小数展示，不在前端做统计计算。
- **币种口径（FIX-01）**：同一项目只允许一种预算币种，因此项目内所有预算金额可直接累加；总览与分析统一输出该项目预算币种，项目没有预算时输出默认 `CNY`。系统不提供汇率换算，币种冲突直接拒绝而不是静默折算。

## 4. API 清单

统一前缀 `/api/v1/projects/{project_id}/cost`，沿用既有成功信封（`data` / `page` / `request_id`）、错误格式（`error.code/message/details` + `request_id`）与项目范围校验（项目不存在返回 404）。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/budgets` | 预算列表（支持 `status` 筛选） |
| POST | `/budgets` | 新建预算 |
| GET | `/budgets/{budget_id}` | 预算详情 |
| PATCH | `/budgets/{budget_id}` | 编辑预算 |
| GET | `/subjects` | 科目列表（`tree=true` 返回树，`include_inactive` 控制停用） |
| POST | `/subjects` | 新建科目 |
| PATCH | `/subjects/{subject_id}` | 编辑/启停科目 |
| POST | `/subjects/seed-defaults` | 初始化 8 类默认科目 |
| GET | `/contracts` | 合同列表 |
| POST | `/contracts` | 登记合同 |
| GET | `/contracts/{contract_id}` | 合同详情 |
| PATCH | `/contracts/{contract_id}` | 编辑合同 |
| GET | `/contracts/{contract_id}/changes` | 合同变更记录 |
| POST | `/contracts/{contract_id}/changes` | 登记合同变更 |
| GET | `/expenses` | 支出列表（`status`/`subject_id`/`contract_id`/`date_from`/`date_to`） |
| POST | `/expenses` | 新增支出 |
| GET | `/expenses/{expense_id}` | 支出明细 |
| PATCH | `/expenses/{expense_id}` | 修改支出（仅 draft） |
| POST | `/expenses/{expense_id}/confirm` | 确认支出 |
| POST | `/expenses/{expense_id}/cancel` | 取消支出 |
| POST | `/expenses/{expense_id}/corrections` | 更正已确认支出（保留原记录） |
| DELETE | `/expenses/{expense_id}` | 删除未确认支出 |
| GET | `/summary` | 成本汇总（含 `currency` 与 `currency_rule`，币种口径见第 3 节） |
| GET | `/analysis` | 按科目/合同/月份分析 |
| GET | `/alerts` | 超预算与接近预算预警 |

现有项目管理、成员、WBS 与进度 API 未改动，路由互不影响。

## 5. 前端

新增 `apps/web/src/app/(app)/cost/`（`page.tsx` + `cost-workspace.tsx`），并在 `apps/web/src/lib/api-client.ts` 增加成本 API 封装。页面区域：

1. 成本总览：预算总额、合同金额、实际支出（已确认）、预算余额、执行率。
2. 成本预警：后端返回的预警列表。
3. 预算管理：列表、新建、编辑；表单含币种输入并展示币种规则（FIX-01）：同一项目只允许一种币种、新建默认沿用项目币种、仅单条预算时可改币种、不做汇率换算。
4. 成本科目：多级科目树与维护（含初始化默认科目）。
5. 合同管理：合同列表、登记、变更记录查看与登记。
6. 实际支出：筛选（状态/科目/合同/日期）、登记、确认、取消、更正。
7. 成本分析：按科目、按合同、按月份。

页面提供加载中、空数据、错误与重试状态；金额两位小数；表单前端校验（金额格式、必填项）；确认支出/取消支出使用确认对话框；顶部黄色提示明确说明**数据仅保存在运行时内存中，服务重启后全部丢失**。未改动已验收的项目管理与进度页面。

## 6. 测试与质量门（本地实测，含 FIX-01）

### 后端
| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | 通过 |
| Mypy | `mypy app` | 通过 |
| Pytest | `pytest tests --ignore=tests/test_b1_database.py` | **130 passed**（既有 76 项 + `test_cost.py` 37 项 + `test_cost_fix01.py` 17 项） |

按治理要求，`tests/test_b1_database.py` 未运行（数据库实施未授权）。

`apps/api/tests/test_cost.py` 覆盖：预算创建/查询/编辑、预算编号唯一、科目多级结构、科目循环父子拦截、合同登记与金额计算、合同变更记录、未确认变更不计入、支出新增/查询/筛选、草稿不计入实际成本、已确认计入统计、已确认禁止普通改金额、更正保留历史、预算执行率、零预算除零保护、按科目/合同/月份统计、接近预算预警、超预算预警、科目超支预警、合同超支预警、未编科目预算不误报、不存在资源的错误处理、应用实例数据隔离、金额精度与边界、取消支出后统计变化、停用科目、项目隔离。

`apps/api/tests/test_cost_fix01.py`（FIX-01 回归测试，17 项）覆盖：
- 预算币种：同项目相同币种正常创建、不同币种创建 422 且不落库、编辑产生冲突 422 且原币种不变、项目仅一条预算时允许改币种、无预算时可建任意币种、汇总/分析币种与预算币种一致、无预算时默认 `CNY`。
- 科目树：三层科目整体移动到另一父节点、子树移到根节点后全部后代层级正确、自引用与循环父子仍被拦截、移动失败（循环/父级不存在）后原树结构与层级不变。
- 支出编号：正常连续生成、删除首条后继续递增、删除中间记录后继续递增、不同日期互不影响、已有较大手工序号时正确递增、连续创建 20 条无重复。

### 前端
| 检查 | 命令 | 结果 |
| --- | --- | --- |
| ESLint | `pnpm --filter web lint` | 通过 |
| TypeScript | `pnpm --filter web typecheck` | 通过 |
| Vitest | `pnpm --filter web test` | **79 passed**（`cost-workspace.test.tsx` 19 项） |
| Next.js production build | `pnpm --filter web build` | 通过 |

前端测试覆盖：总览加载与内存提示、预警展示、科目树、预算创建（含金额校验）与编辑、预算表单币种规则展示与项目币种沿用、币种冲突业务错误提示、合同登记与变更记录、支出登记与确认（确认对话框）、支出筛选与清除、更正（含原因必填校验）、取消支出确认、统计展示、总览接口失败与重试、预算接口失败与重试、空项目、项目无成本数据空状态。

### GitHub Actions（功能提交 `218ce32`）

| 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | [49236233226](https://github.com/bartluo/construction/actions/runs/49236233226) | success | api-test `success`、worker-test `success`、compose-validate `success` |
| frontend-ci | [49236233081](https://github.com/bartluo/construction/actions/runs/49236233081) | success | web-check `success`（ESLint / TypeScript / Vitest / Next.js build 全部 success） |

两个工作流均因本次提交的文件路径命中过滤器而实际触发并运行完成，非路径过滤跳过。

报告提交 `9c9e56c` 仅修改 `docs/reports/P1_COST_001_REPORT.md`，未命中 backend-ci / frontend-ci 的路径过滤器，**两个工作流在该提交上均未触发**（`gh run list` 无对应 Run）。该提交不含代码或依赖变更，代码质量以功能提交 `218ce32` 上的 Run 结果为准。

### GitHub Actions（FIX-01）

| 提交 | 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- | --- |
| `912f994`（FIX-01 功能修复） | backend-ci | [49239262106](https://github.com/bartluo/construction/actions/runs/49239262106) | **failure** | api-test `failure`（Pytest 步骤） |
| `912f994` | frontend-ci | [49239262272](https://github.com/bartluo/construction/actions/runs/49239262272) | success | web-check `success` |
| `4e5f5e0`（仅后端测试断言修正） | backend-ci | [49239760451](https://github.com/bartluo/construction/actions/runs/49239760451) | success | api-test `success`（Ruff / Mypy / Pytest 各步骤 success）、worker-test `success`、compose-validate `success` |
| `4e5f5e0` | frontend-ci | 未触发 | — | 该提交只改 `apps/api/tests/test_cost_fix01.py`，未命中 `apps/web/**` 等路径过滤器 |

关于 `912f994` 上 backend-ci 的失败：`test_expense_code_no_duplicates_in_repository` 依赖 `list_expenses` 的返回顺序取「第一条」再删除，而该顺序在不同运行环境不一致，导致删除的不是预期记录、断言期望值不成立。**业务代码无缺陷**；已将断言改为直接使用创建时返回的对象，并断言最终编号集合，本地 `130 passed` 与 CI api-test `success` 均验证修复。`4e5f5e0` 未改动任何前端文件，前端质量以 `912f994` 上的 frontend-ci Run `49239262272` 与本地 ESLint / TypeScript / Vitest / build 结果为准，不宣称该提交 CI 全绿。

## 7. 数据与治理声明

- **内存数据**：成本预算、科目、合同、变更、支出、更正数据仅保存在应用进程内存（`InMemoryCostRepository`，`RLock` 保护的进程内字典），**服务重启后全部丢失**，未做任何持久化。该限制已在 API 文档、页面提示中明确说明。
- **未触碰数据库（含 FIX-01）**：本轮未连接本地业务 PostgreSQL，未访问既有九张业务表，未引用未授权 ORM，未新增 SQLAlchemy 业务模型或 Alembic 迁移，未执行任何 DDL / DML / 迁移 / downgrade，未修改 RLS、数据库角色或权限策略，未删除或回滚历史数据库代码与迁移。成本测试路径不触发数据库连接。
- **治理状态保持不变**：GD-06 = DEFER；GD-07 = HOLD；G0 / Design Gate = HOLD；B1/B2/B3 = NOT AUTHORIZED；ORM / Alembic = NOT AUTHORIZED；DDL / DML = NOT AUTHORIZED。未伪造任何授权、审批编号、签名或日期。
- 未新增审计类文档，仅本实施报告。

## 8. 提交记录

| 提交 | SHA | 内容 |
| --- | --- | --- |
| 功能提交 | `218ce3294855131702cdedaa0b74fbd715af0811` | 后端模块/路由/注册 + 后端测试 + 前端工作区/api-client + 前端测试 |
| 报告提交 | `9c9e56c2aaedbc26ecee6ab61b974983e36d52cd` | 本报告 |
| FIX-01 功能修复提交 | `912f99449198b8b8e01b056e3dacd7b3d48f0c16` | 预算币种一致性、科目树层级重算、支出编号 + 前端币种规则与回归测试 |
| FIX-01 测试断言修正提交 | `4e5f5e03b4fb130ea0ce84aafdc1a34e0aa0d26d` | 仅 `apps/api/tests/test_cost_fix01.py` 去除对列表顺序的依赖 |
| FIX-01 报告提交 | `1f70e39ea4cc94266d9a581a9c08f73ea3be3772` | 本报告第 2、3、5、6、8 节补充 FIX-01（仅 `docs/`，未触发 CI） |

FIX-01 文件变更范围：

- 修改：`apps/api/app/modules/cost.py`（`_ensure_budget_currency`、`_recalculate_subtree_levels`、`_next_expense_code`、`DEFAULT_CURRENCY` / `CURRENCY_RULE`、`CostSummary.currency_rule`）、`apps/web/src/app/(app)/cost/cost-workspace.tsx`（预算表单币种输入与规则说明）、`apps/web/src/lib/api-client.ts`（`CostSummary.currency_rule`）
- 新增：`apps/api/tests/test_cost_fix01.py`
- 修改：`apps/web/tests/components/cost-workspace.test.tsx`（币种规则与冲突回归测试）
- 未改动：项目管理、WBS、进度模块、成本 API 路由与前端页面结构、数据库相关代码

文件变更范围：

- 新增：`apps/api/app/modules/cost.py`、`apps/api/app/api/cost.py`、`apps/api/tests/test_cost.py`、`apps/web/src/app/(app)/cost/cost-workspace.tsx`、`apps/web/tests/components/cost-workspace.test.tsx`
- 修改：`apps/api/app/main.py`（注册成本仓储与路由）、`apps/web/src/app/(app)/cost/page.tsx`（替换占位页）、`apps/web/src/lib/api-client.ts`（追加成本 API 类型与函数）
- 未改动：既有项目管理、WBS、进度模块与数据库相关代码
