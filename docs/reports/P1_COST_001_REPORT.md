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

### 2.1 成本预算
- 新建 / 查询列表 / 详情 / 编辑预算，字段：名称、编号、项目 ID、预算总金额、币种、编制日期、说明、状态、创建与更新时间。
- 支持按项目筛选（路径本身已限定项目）与按状态筛选。
- 金额合法性校验：必须为有限非负金额，保留两位小数（`ROUND_HALF_UP`）。
- 同一项目内预算编号唯一，重复返回 409。

### 2.2 成本科目
- 字段：科目编码、名称、科目类型、父级科目、说明、启用状态、科目预算金额。
- 内置 8 类初始科目：人工费（01 / labor）、材料费（02 / material）、机械使用费（03 / machine）、专业分包费（04 / subcontract）、劳务分包费（05 / labor_service）、措施费（06 / measure）、管理费（07 / overhead）、其他费用（08 / other），通过 `POST /subjects/seed-defaults` 初始化。
- 多级结构（`parent_id` + `level`）、树形查询、创建、编辑、启停。
- 同一项目内科目编码唯一（409）；禁止自引用与循环父子（422）；停用科目不可登记新支出（422）。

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
| GET | `/summary` | 成本汇总 |
| GET | `/analysis` | 按科目/合同/月份分析 |
| GET | `/alerts` | 超预算与接近预算预警 |

现有项目管理、成员、WBS 与进度 API 未改动，路由互不影响。

## 5. 前端

新增 `apps/web/src/app/(app)/cost/`（`page.tsx` + `cost-workspace.tsx`），并在 `apps/web/src/lib/api-client.ts` 增加成本 API 封装。页面区域：

1. 成本总览：预算总额、合同金额、实际支出（已确认）、预算余额、执行率。
2. 成本预警：后端返回的预警列表。
3. 预算管理：列表、新建、编辑。
4. 成本科目：多级科目树与维护（含初始化默认科目）。
5. 合同管理：合同列表、登记、变更记录查看与登记。
6. 实际支出：筛选（状态/科目/合同/日期）、登记、确认、取消、更正。
7. 成本分析：按科目、按合同、按月份。

页面提供加载中、空数据、错误与重试状态；金额两位小数；表单前端校验（金额格式、必填项）；确认支出/取消支出使用确认对话框；顶部黄色提示明确说明**数据仅保存在运行时内存中，服务重启后全部丢失**。未改动已验收的项目管理与进度页面。

## 6. 测试与质量门（本地实测）

### 后端
| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app tests` | 通过 |
| Mypy | `mypy app` | 通过 |
| Pytest | `pytest tests --ignore=tests/test_b1_database.py` | **113 passed**（含既有 76 项 + 新增成本测试 37 项） |

按治理要求，`tests/test_b1_database.py` 未运行（数据库实施未授权）。

`apps/api/tests/test_cost.py` 覆盖：预算创建/查询/编辑、预算编号唯一、科目多级结构、科目循环父子拦截、合同登记与金额计算、合同变更记录、未确认变更不计入、支出新增/查询/筛选、草稿不计入实际成本、已确认计入统计、已确认禁止普通改金额、更正保留历史、预算执行率、零预算除零保护、按科目/合同/月份统计、接近预算预警、超预算预警、科目超支预警、合同超支预警、未编科目预算不误报、不存在资源的错误处理、应用实例数据隔离、金额精度与边界、取消支出后统计变化、停用科目、项目隔离。

### 前端
| 检查 | 命令 | 结果 |
| --- | --- | --- |
| ESLint | `pnpm --filter web lint` | 通过 |
| TypeScript | `pnpm --filter web typecheck` | 通过 |
| Vitest | `pnpm --filter web test` | **77 passed**（新增 `cost-workspace.test.tsx` 17 项） |
| Next.js production build | `pnpm --filter web build` | 通过 |

前端测试覆盖：总览加载与内存提示、预警展示、科目树、预算创建（含金额校验）与编辑、合同登记与变更记录、支出登记与确认（确认对话框）、支出筛选与清除、更正（含原因必填校验）、取消支出确认、统计展示、总览接口失败与重试、预算接口失败与重试、空项目、项目无成本数据空状态。

### GitHub Actions（功能提交 `218ce32`）

| 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | [49236233226](https://github.com/bartluo/construction/actions/runs/49236233226) | success | api-test `success`、worker-test `success`、compose-validate `success` |
| frontend-ci | [49236233081](https://github.com/bartluo/construction/actions/runs/49236233081) | success | web-check `success`（ESLint / TypeScript / Vitest / Next.js build 全部 success） |

两个工作流均因本次提交的文件路径命中过滤器而实际触发并运行完成，非路径过滤跳过。

报告提交 `9c9e56c` 仅修改 `docs/reports/P1_COST_001_REPORT.md`，未命中 backend-ci / frontend-ci 的路径过滤器，**两个工作流在该提交上均未触发**（`gh run list` 无对应 Run）。该提交不含代码或依赖变更，代码质量以功能提交 `218ce32` 上的 Run 结果为准。

## 7. 数据与治理声明

- **内存数据**：成本预算、科目、合同、变更、支出、更正数据仅保存在应用进程内存（`InMemoryCostRepository`，`RLock` 保护的进程内字典），**服务重启后全部丢失**，未做任何持久化。该限制已在 API 文档、页面提示中明确说明。
- **未触碰数据库**：本轮未连接本地业务 PostgreSQL，未访问既有九张业务表，未引用未授权 ORM，未新增 SQLAlchemy 业务模型或 Alembic 迁移，未执行任何 DDL / DML / 迁移 / downgrade，未修改 RLS、数据库角色或权限策略，未删除或回滚历史数据库代码与迁移。成本测试路径不触发数据库连接。
- **治理状态保持不变**：GD-06 = DEFER；GD-07 = HOLD；G0 / Design Gate = HOLD；B1/B2/B3 = NOT AUTHORIZED；ORM / Alembic = NOT AUTHORIZED；DDL / DML = NOT AUTHORIZED。未伪造任何授权、审批编号、签名或日期。
- 未新增审计类文档，仅本实施报告。

## 8. 提交记录

| 提交 | SHA | 内容 |
| --- | --- | --- |
| 功能提交 | `218ce3294855131702cdedaa0b74fbd715af0811` | 后端模块/路由/注册 + 后端测试 + 前端工作区/api-client + 前端测试 |
| 报告提交 | `9c9e56c2aaedbc26ecee6ab61b974983e36d52cd` | 本报告 |

文件变更范围：

- 新增：`apps/api/app/modules/cost.py`、`apps/api/app/api/cost.py`、`apps/api/tests/test_cost.py`、`apps/web/src/app/(app)/cost/cost-workspace.tsx`、`apps/web/tests/components/cost-workspace.test.tsx`
- 修改：`apps/api/app/main.py`（注册成本仓储与路由）、`apps/web/src/app/(app)/cost/page.tsx`（替换占位页）、`apps/web/src/lib/api-client.ts`（追加成本 API 类型与函数）
- 未改动：既有项目管理、WBS、进度模块与数据库相关代码
