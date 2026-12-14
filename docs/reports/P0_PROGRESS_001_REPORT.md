# P0-PROGRESS-001 施工进度管理与 WBS 任务分解 — 实施报告

## 1. 结论

本轮在已验收的项目管理模块之上新增施工进度管理与 WBS 任务分解，后端与前端均为可实际操作的功能，所有前端操作均调用真实 API。

- 存储实现：内存 Repository（`InMemoryTaskRepository`），独立 Repository 协议 `TaskRepository`。
- 数据生命周期：仅保存在服务进程内存中，**服务重启后丢失**，不构成持久化能力。
- 数据库：**未触碰**。未连接任何 PostgreSQL，未使用既有九张业务表，未引用九表 ORM，未执行 Alembic / DDL / DML / 迁移 / downgrade，未修改 RLS、数据库角色或权限策略。
- 治理状态不变：GD-06 = DEFER，GD-07 = HOLD，G0 = HOLD，B1/B2/B3 = NOT AUTHORIZED，ORM/Alembic、DDL/DML = NOT AUTHORIZED。
- 未重做已验收的项目管理模块；仅复用其响应信封、错误处理、请求追踪与前端 API Client、DataTable / Button / ConfirmDialog / StatusBadge 组件。

## 2. 基线

- 仓库：`bartluo/construction`，分支 `main`。
- 起始基线：`1b5e178e59e10ab28097b4637b1c9857974dfeb5`（fetch 后确认远程 HEAD 与本地一致，工作区干净）。
- 本轮提交 SHA：见第 8 节。

## 3. 后端实现

### 3.1 新增文件

- `apps/api/app/modules/wbs.py`：任务模型、校验、`TaskRepository` 协议、`InMemoryTaskRepository`、进度汇总算法。
- `apps/api/app/api/wbs.py`：WBS 与进度路由。
- `apps/api/app/main.py`：注册 `app.state.task_repository` 与 `wbs_router`（`prefix="/api/v1"`）。

### 3.2 任务字段

任务编号 `code`、任务名称 `name`、父任务 ID `parent_id`、项目 ID `project_id`、任务层级 `level`、计划开始 `planned_start`、计划结束 `planned_end`、实际开始 `actual_start`、实际结束 `actual_end`、计划完成百分比 `planned_percent`、实际完成百分比 `actual_percent`、任务状态 `status`、负责人 `owner`、备注 `note`、创建时间 `created_at`、更新时间 `updated_at`，另有排序号 `order_index`。

任务状态：`not_started`（未开始）、`in_progress`（进行中）、`paused`（已暂停）、`completed`（已完成）。

### 3.3 功能与规则

| 功能 | 规则 |
| --- | --- |
| 创建任务 | 校验编号唯一（同项目内）、父任务存在；`level = 父任务.level + 1`，同级追加到末尾 |
| 编辑任务 | 支持改编号（唯一校验）、改父任务；禁止自身为父、禁止形成循环（不能挂到自己的后代下）；改父任务后层级重算并重排新旧同级顺序 |
| 删除任务 | 级联删除全部子孙任务，返回 `removed_tasks` 数量；删除后同级重新编号 |
| 查询 | 详情、按项目列表（按层级+排序号）、按父任务查子任务、仅根任务过滤 |
| 排序 | `order_index` 调整，超出同级范围返回业务规则错误 |
| 进度维护 | 更新实际完成百分比、实际开始/结束日期、状态；每次调整写入历史（调整时间、调整前后百分比、前后状态、前后实际日期、备注） |
| 百分比校验 | 0～100，越界由请求模型返回 422 |
| 日期校验 | 计划结束 ≥ 计划开始；实际结束 ≥ 实际开始；合并完整资源后校验，部分更新不会绕过 |
| 已完成约束 | `status = completed` 时 `actual_percent` 必须为 100（创建、编辑、进度调整均校验） |
| 项目进度汇总 | 见 3.4 |

### 3.4 进度汇总口径（可解释，无虚构权重）

1. **叶子任务**（无子任务）：实际进度取自身 `actual_percent`。
2. **父任务**：有效进度为其子任务有效进度的**算术平均值**，逐层向上递归；父任务自身的 `actual_percent` 字段保留原值，但**不计入项目总进度**，避免父子重复计入。
3. **项目总体实际进度**：全部**叶子任务**实际进度的等权平均值（未设置权重，不虚构工程量或合同金额权重）。
4. **计划进度**：任务设置了 `planned_percent` 时取其值；否则按计划起止日期线性折算（今天 ≤ 开始为 0%，今天 ≥ 结束为 100%，中间按天数比例）。项目计划进度为叶子任务计划进度的等权平均值。
5. **偏差** `variance = 实际 - 计划`；**滞后任务**：`status != completed` 且 `有效进度 < 计划进度`。滞后列表同时包含产生偏差的父任务与叶子任务，便于定位。
6. 项目无任务时全部为 0。

响应中的 `rule` 字段直接返回上述口径，前端展示，保证用户可见的解释。

### 3.5 API 契约

统一响应信封 `{ data, page?, notice, request_id }`，统一错误体 `{ error: { code, message, details }, request_id }`，透传/生成 `X-Request-ID`，`notice` 声明为演示数据。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/wbs` | 任务列表，支持 `parent_id`、`roots_only`、分页 |
| POST | `/api/v1/projects/{project_id}/wbs` | 创建任务 / 子任务 |
| GET | `/api/v1/projects/{project_id}/wbs/{task_id}` | 任务详情 |
| PATCH | `/api/v1/projects/{project_id}/wbs/{task_id}` | 编辑任务 |
| DELETE | `/api/v1/projects/{project_id}/wbs/{task_id}` | 删除任务（级联子任务） |
| GET | `/api/v1/projects/{project_id}/wbs/{task_id}/children` | 按父任务查子任务 |
| POST | `/api/v1/projects/{project_id}/wbs/{task_id}/progress` | 记录进度调整 |
| POST | `/api/v1/projects/{project_id}/wbs/{task_id}/move?order_index=N` | 调整同级排序 |
| GET | `/api/v1/projects/{project_id}/progress` | 项目进度汇总 |
| GET | `/api/v1/projects/{project_id}/progress/history` | 进度调整历史，支持 `task_id` 过滤 |

不存在的项目：404（由项目仓储判定）；不存在的任务/父任务：404；编号重复：409；循环父子、日期、百分比、已完成约束、空进度提交：422。

## 4. 前端实现

- `apps/web/src/app/(app)/progress/page.tsx`：进度页面入口。
- `apps/web/src/app/(app)/progress/progress-workspace.tsx`：可操作业务界面。
- `apps/web/src/lib/api-client.ts`：新增 WBS / 进度类型与函数，复用 `apiGetEnvelope` / `apiRequest` / `describeApiError`。

功能：

1. 项目选择（来自项目 API，失败可重试，空列表提示先建项目）。
2. WBS 树形展示（按 `parent_id` 缩进展开，保留同级排序，孤立节点不静默隐藏）。
3. 新建任务、新建子任务（自动带父编号前缀）、编辑、删除（二次确认，提示会级联删除子任务）。
4. 同级上移 / 下移。
5. 计划起止、实际起止日期展示与录入。
6. 实际完成百分比行内编辑、任务状态下拉，均调用进度接口。
7. 父任务显示"汇总 x%"（后端汇总值），避免误读。
8. 项目整体统计：任务总数、各状态数量、实际进度、计划进度、偏差。
9. 计划 vs 实际对比与口径说明。
10. 滞后任务列表与行内"滞后"标记。
11. 进度调整历史表格（时间、进度变化、状态变化、实际日期变化、备注）。
12. 加载态、空状态、错误态与重试；操作失败展示后端错误，不伪造成功。

演示声明在页面顶部固定展示：数据仅运行时保留，无真实身份认证或授权。

## 5. 自动化测试

### 5.1 后端（`apps/api/tests/test_wbs.py`，新增 8 项）

覆盖：层级与父子关系（含三层）、按父任务查子任务、根任务过滤、排序与越界、编号重复（创建与编辑，不同项目可复用）、自引用与循环父子拦截、改挂父任务后层级重算、级联删除子任务与数量、日期倒挂（创建与部分更新）、百分比边界（-1 / 101 / 150 / 100）、已完成必须 100%、进度调整与历史记录（前后值、时间、日期变化、备注、任务过滤）、汇总（叶子等权平均、父任务不重复计入、状态计数、计划折算、偏差、滞后列表、空任务项目）、注入固定"今天"验证计划进度按日期驱动、不存在项目与任务、`X-Request-ID` 追踪、不同应用实例间数据隔离。

### 5.2 前端（`apps/web/tests/components/progress-workspace.test.tsx`，新增 9 项）

覆盖：树展开层级与孤立节点、加载项目/WBS/统计/滞后提示、新建任务与子任务、编辑、删除确认、行内进度与状态更新、排序、历史展示、进度提交失败展示后端错误、任务与统计加载失败重试、历史加载失败重试、项目列表失败重试与空列表提示。

## 6. 质量检查（实际执行结果）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `apps/api/.venv/Scripts/ruff check app tests` | All checks passed |
| Mypy | `apps/api/.venv/Scripts/mypy app` | Success: no issues found in 26 source files |
| Pytest | `pytest --ignore=tests/test_b1_database.py` | 71 passed, 2 warnings（FIX-01 后为 76 passed） |
| ESLint | `pnpm --filter web lint` | No ESLint warnings or errors |
| TypeScript | `pnpm --filter web typecheck` | 通过（tsc --noEmit 无输出） |
| Vitest | `pnpm --filter web test` | 10 files / 60 tests passed |
| Next.js build | `pnpm --filter web build` | 成功，生成 `/progress` 静态路由 |

说明：`tests/test_b1_database.py` 依赖 B1 数据库测试环境，本轮无数据库授权，按基线惯例忽略，未删除、未修改该文件。`ruff format --check` 未纳入质量门槛（基线中多个已验收文件本身未格式化），本轮未对已验收文件做格式化改写。

## 7. 已知限制

- 数据仅在进程内存中，重启丢失；无持久化、无并发多实例共享。
- 无真实身份认证与权限控制，页面与 API 均为演示级。
- 无任务权重；汇总采用等权平均。
- 进度历史在 P0-PROGRESS-001-FIX-01 后覆盖 `PATCH` 与 `POST .../progress` 两条路径（见 7A）。
- 前端仅提供同级排序，不支持跨父级拖拽移动。

## 7A. 修复 P0-PROGRESS-001-FIX-01：统一 WBS 进度变更历史记录

原实现中，`PATCH /api/v1/projects/{project_id}/wbs/{task_id}` 修改 `actual_percent` / `actual_start` / `actual_end` / `status` 时不写历史，只有 `POST .../progress` 会写，属于两套逻辑不一致。

修复内容：

1. 在 `InMemoryTaskRepository` 中抽取唯一历史写入点 `_append_history(before, after, note)` 与判定方法 `_progress_changed`，`PATCH` 与 `POST .../progress` 均调用同一方法，格式完全一致。
2. `PATCH` 若改变了 `actual_percent`、`status`、`actual_start`、`actual_end` 任一字段，在同一把锁的同一操作内写入一条完整快照历史（变更前后百分比、状态、实际开始/结束日期、时间、`project_id`、`task_id`、`note`）。
3. 一次 `PATCH` 修改多个进度字段只生成一条记录。
4. 只改名称、编号、备注、负责人、父子关系、排序等非进度字段，或提交与当前完全相同的进度值时，不生成历史。
5. 历史写入位于校验与任务写入之后：校验失败（含已完成必须 100%、日期倒挂、百分比越界）时任务与历史均不变，不会留下部分修改。
6. 历史查询按 `changed_at` 升序返回（原有逻辑，本轮补充测试断言）。

新增后端测试 5 项（`apps/api/tests/test_wbs.py`）：PATCH 改百分比/状态产生历史；PATCH 改实际开始/结束与多字段合并为一条；PATCH 改非进度字段或相同值不产生历史；PATCH 校验失败任务与历史均不变；PATCH 与 POST 历史字段集合一致、时间有序，并在仓储层直接断言记录内容。

前端历史展示已按通用字段渲染（百分比、状态、实际日期、备注、时间），无需修改页面，Vitest 保持 60 项通过。

修复后质量结果：Ruff All checks passed；Mypy 26 个源文件无问题；Pytest **76 passed**；ESLint 无告警；TypeScript 通过；Vitest 10 files / 60 tests passed；Next.js build 成功（含 `/progress`）。

修复提交 SHA 与 CI 结果见第 8 节。

## 8. 提交与 CI

- 功能提交 SHA：`41e154ea2ddd99cd012fbb87be30943a89282c8c`（已推送 `main`）。
- 报告回填提交：`d6d763a0ad414e8e09a42514e76e1ae7cf8f28d8`。
- 修复提交 SHA：`d1c6f9c5b034610dfc4b56cab82f85a95aff2ff1`（P0-PROGRESS-001-FIX-01，已推送 `main`）。
  - backend-ci Run `49228310515`：success；Job `worker-test` success、`api-test` success（Ruff / Mypy / Pytest 无数据库步骤均通过）、`compose-validate` success。
  - frontend-ci 未触发：工作流路径过滤仅匹配 `apps/web/**` 等路径，本次修复未改动前端文件；前端 ESLint / TypeScript / Vitest / Next.js build 已在本地全部通过（见 7A）。
- CI Run 与 Job 结果（对应提交 `41e154e`）：
  - backend-ci Run `49226274879`：success；Job `worker-test` success、`api-test` success、`compose-validate` success。
  - frontend-ci Run `49226274867`：success；Job `web-check` success。
  - 仅出现 `actions/checkout` 等 Action 的 Node 20 弃用提示，不影响结果。

## 9. 数据库声明

本轮**未触碰数据库**：未连接本地业务 PostgreSQL，未访问九张业务表，未引用未经授权的九表 ORM，未执行 Alembic / DDL / DML / 迁移 / downgrade，未修改 RLS、数据库角色或权限策略，未宣称具备持久化能力。
