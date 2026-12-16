# P1-SCHEDULE-001 施工计划与关键线路模块交付报告

## 1. 基线、提交与最终状态

| 项目 | 值 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 基线 SHA | `7bcf48fd7dc90462f2f539b2090cedb133db5403` |
| 功能提交 | `6160578d3bd370e2062f08193afb1132b0ee3c31` |
| 报告提交前 HEAD | `6160578d3bd370e2062f08193afb1132b0ee3c31` |
| 报告提交后 HEAD | 以 `git rev-parse HEAD` 实际输出为准 |

功能提交包含全部后端、前端、测试代码；报告文件随后单独提交，因此功能 HEAD 保持不变，便于 CI 与代码一一对应。

## 2. 变更清单

基线至功能提交共 15 个文件，8011 行新增、0 行删除。

### 后端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 | 领域模型、`InMemoryScheduleRepository`、CPM、状态机、基准/偏差/变更/事件/统计 |
| `apps/api/app/api/schedule.py` | 新增 | 40 个 HTTP 操作，统一分页、响应信封、异常与 InMemory 提示 |
| `apps/api/app/main.py` | 修改 | 注册 `schedule_repository` 与 schedule router，注入 WBS 只读查询 |
| `apps/api/tests/test_schedule.py` | 新增 | 44 个后端测试用例 |

### 前端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/schedule/page.tsx` | 新增 | 页面入口、元数据与 `PermissionGate` |
| `apps/web/src/app/(app)/schedule/types.ts` | 新增 | 12 个分区定义、标签、空数据与共享类型 |
| `apps/web/src/app/(app)/schedule/schedule-ui.tsx` | 新增 | 面板、字段、表格、指标、空态与错误态基础组件 |
| `apps/web/src/app/(app)/schedule/schedule-workspace.tsx` | 新增 | 项目切换、加载编排、搜索/筛选/分页、防重复提交与刷新 |
| `apps/web/src/app/(app)/schedule/sections-plan.tsx` | 新增 | 总览、计划列表、计划任务分区 |
| `apps/web/src/app/(app)/schedule/sections-network.tsx` | 新增 | 逻辑关系、里程碑、基准、关键线路分区 |
| `apps/web/src/app/(app)/schedule/sections-control.tsx` | 新增 | 偏差、变更、延期风险、版本历史、计划归档分区 |
| `apps/web/src/lib/api-client.ts` | 修改 | 施工计划类型、标签与 36 个 API 函数 |
| `apps/web/src/lib/permissions/codes.ts` | 修改 | 施工计划展示权限码与权限组 |
| `apps/web/src/lib/navigation/menu.ts` | 修改 | `/schedule` 菜单项 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 新增 | 17 个前端测试用例 |

## 3. 后端业务能力

### 3.1 领域模型与通用机制

- 计划、任务、逻辑关系、里程碑、基准快照、变更、事件、偏差与统计均已建模。
- `InMemoryScheduleRepository` 使用 `RLock` 保护项目级状态、编号自增和写操作；返回深拷贝，避免外部修改内部状态。
- 所有对象按 `project_id` 隔离；写操作失败不产生部分写入。
- 写操作统一接受 `operator`、`reason`、`idempotency_key`；幂等键按操作与项目维度复用。
- 事件历史只追加，可按实体过滤，用于版本与操作追溯。
- 计划编号、任务编号等由内存计数器生成，并发下保持唯一。

### 3.2 状态机与规则

| 对象 | 状态/动作规则 |
| --- | --- |
| 计划 | `draft → pending_review → approved/rejected`；`approved → published/draft`；`published → archived`；`archived` 为终态 |
| 已发布/归档计划 | 禁止直接修改计划、任务、逻辑关系与里程碑写入 |
| 任务 | `not_started/in_progress/completed/blocked`；完成要求实际完成度 100%；已完成任务重新打开必须给出原因 |
| 逻辑关系 | `FS/SS/FF/SF` 支持 Lag/Lead；拒绝自依赖、重复关系与环路 |
| 里程碑 | 必须关联“里程碑任务”；任务工期必须为 0；支持完成与重新打开 |
| 基准 | 从当前任务与里程碑生成不可变快照；支持当前版本对比与两个版本对比 |
| 变更 | `pending → approved/rejected`；仅 `approved` 可执行；执行后进入 `executed` 并产生事件 |

### 3.3 CPM 与风险计算

- 正向计算 ES/EF，反向计算 LS/LF、总时差 TF 与自由时差 FF。
- 关键线路从无紧前关键任务根节点回溯，输出可读任务编码链；关键任务输出任务 ID。
- 多关键线路、零工期里程碑、无依赖网络均可计算。
- 无效或不受支持的关系写入事件与提示，不静默丢弃。
- 偏差计算结合计划完成度、实际完成度、预测日期、关键任务延期与到期窗口。
- 延期风险按 `low/medium/high/critical` 分级，并可追溯到任务或里程碑。

### 3.4 只读跨模块关联

- WBS 仅通过 `wbs_lookup(project_id, wbs_task_id)` 读取，用于任务存在性与项目归属校验。
- 若 WBS 任务不存在、跨项目或同一计划重复绑定，则拒绝写入。
- 不写回 WBS、项目或任何其它已验收模块。

## 4. API 清单

统一前缀：`/api/v1/projects/{project_id}/schedule`。共 40 个操作，所有响应包含 InMemory 重启丢失与权限码仅展示的 `notice`。

| 分组 | 方法与路径 |
| --- | --- |
| 项目级 | `GET /overview`、`GET /statistics`、`GET /warnings`、`GET /events` |
| 计划 | `GET/POST /plans`、`GET/PATCH /plans/{plan_id}`、`POST /plans/{plan_id}/copy`、`POST /plans/{plan_id}/submit`、`POST /plans/{plan_id}/review`、`POST /plans/{plan_id}/publish`、`POST /plans/{plan_id}/archive`、`POST /plans/{plan_id}/revise`、`GET /plans/{plan_id}/versions` |
| 计划任务 | `GET/POST /plans/{plan_id}/tasks`、`PATCH/DELETE /plans/{plan_id}/tasks/{task_id}` |
| 逻辑关系 | `GET/POST /plans/{plan_id}/relations`、`PATCH/DELETE /plans/{plan_id}/relations/{relation_id}` |
| 里程碑 | `GET/POST /plans/{plan_id}/milestones`、`PATCH /plans/{plan_id}/milestones/{milestone_id}`、`POST /plans/{plan_id}/milestones/{milestone_id}/complete` |
| 基准 | `GET/POST /plans/{plan_id}/baselines`、`GET /plans/{plan_id}/baselines/compare`、`GET /plans/{plan_id}/baselines/{baseline_id}/compare` |
| CPM 与偏差 | `POST /plans/{plan_id}/cpm/calculate`、`GET /plans/{plan_id}/cpm`、`GET /plans/{plan_id}/variance`、`GET /plans/{plan_id}/warnings` |
| 变更 | `GET/POST /plans/{plan_id}/changes`、`POST /plans/{plan_id}/changes/{change_id}/review`、`POST /plans/{plan_id}/changes/{change_id}/execute`、`GET /plans/{plan_id}/changes/{change_id}/impact` |

列表接口返回 `{ data, page, notice }`；单资源与写操作返回 `{ data, notice }`。

## 5. 前端 12 分区

| # | 分区 | 主要能力 |
| --- | --- | --- |
| 1 | 总览 | 计划/任务/关键任务统计、风险分布、InMemory 提示 |
| 2 | 计划列表 | 计划创建、编辑、复制、搜索、状态筛选、分页、选择当前计划 |
| 3 | 计划任务 | 任务创建/编辑/删除、WBS 只读说明、ES/EF/LS/LF/TF 展示 |
| 4 | 逻辑关系 | FS/SS/FF/SF 关系创建/编辑/删除、Lag/Lead、可读关系链 |
| 5 | 里程碑 | 里程碑创建/编辑/完成/重新打开，关联里程碑任务 |
| 6 | 基准 | 基准快照、当前对比、版本间对比 |
| 7 | 关键线路 | CPM 计算、关键线路、ES/EF/LS/LF/TF 表、异常关系提示 |
| 8 | 偏差 | 基准 vs 预测、进度偏差、完工偏差、关键延期 |
| 9 | 变更 | 变更登记、审批、驳回、执行前影响预览与二次确认 |
| 10 | 延期风险 | 风险/预警清单、来源对象与处理提示 |
| 11 | 版本历史 | 计划版本列表、复制归档版本、差异对比入口 |
| 12 | 计划归档 | 计划副本创建与归档入口 |

前端行为：项目切换清空并重载项目级与计划级数据；加载/空态/错误/重试完整；计划与任务支持搜索、状态筛选、分页；破坏性操作使用确认对话框；写操作通过 `busyRef` 防重复提交；生产 UI 不注入静态业务 mock 数据。

## 6. 自动化测试

### 6.1 后端专项测试（44 passed）

测试文件：`apps/api/tests/test_schedule.py`。

覆盖项：

- 计划 CRUD、状态机、发布后写保护、复制、版本历史、幂等与并发编号唯一
- WBS 只读绑定、跨项目拒绝、重复绑定拒绝、任务日期/工期一致性
- FS/SS/FF/SF、Lag/Lead、环路/自依赖/重复关系拒绝、多关键线路、TF/FF、零工期里程碑
- 里程碑创建/更新/完成/重新打开、必须关联里程碑任务
- 基准不可变、当前对比、版本间对比、空任务拒绝
- 进度与预测偏差、到期窗口、关键任务延期、预警可追溯
- 统计、总览、事件历史、变更审批/执行/影响预览
- 项目隔离、任务删除级联、搜索/状态/分页、响应提示

本地命令与结果：

```powershell
$env:PATH = "D:\construction\apps\api\.venv\Scripts;$env:PATH"
ruff check app tests/test_schedule.py                  # All checks passed!
mypy app tests/test_schedule.py                       # Success: no issues found in 45 source files
pytest -q                                             # 365 个测试点全部通过，退出码 0
```

### 6.2 前端测试（193 passed / 19 files）

专项测试文件：`apps/web/tests/components/schedule-workspace.test.tsx`（17 个用例）。

覆盖项：

- 12 分区按精确顺序渲染与切换，InMemory 重启丢失提示
- 项目切换清空重载、错误提示与重试
- 计划/任务搜索、状态筛选与分页
- 计划状态动作、二次确认、取消确认不调用接口
- 任务表 ES/EF/LS/LF/TF、WBS 只读说明
- 逻辑关系创建、可读关系链、删除确认
- 里程碑、基准、CPM、偏差、变更影响、预警、版本与归档操作
- 防重复提交只发出一次请求

本地命令与结果：

```powershell
$env:PATH = "C:\Users\Administrator\.trae-cn\binaries\node\versions\26.14.0;$env:PATH"
npm test -- tests/components/schedule-workspace.test.tsx  # 17 passed
npm test                                                  # Test Files 19 passed, Tests 193 passed
npm run typecheck                                         # exit 0
npm run lint                                              # No ESLint warnings or errors
npm run build                                             # exit 0，/schedule 静态生成成功
```

首次本地构建遇到 `.next/standalone` 陈旧软链导致的 `EPERM`，删除生成目录 `.next` 后重建成功；未修改源码或依赖。

## 7. CI 核验

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| frontend-ci | `49736158231` | `6160578d3bd370e2062f08193afb1132b0ee3c31` | `web-check` (`153213613824`) | success（19 files / 193 tests；ESLint/TypeScript/build 均通过） |
| backend-ci | `49736158302` | `6160578d3bd370e2062f08193afb1132b0ee3c31` | `api-test` (`153213613972`) | success（351 passed, 1 warning；Ruff/Mypy 通过） |
| backend-ci | `49736158302` | `6160578d3bd370e2062f08193afb1132b0ee3c31` | `worker-test` (`153213613957`) | success |
| backend-ci | `49736158302` | `6160578d3bd370e2062f08193afb1132b0ee3c31` | `compose-validate` (`153213613605`) | success |

CI 的 API 测试按既定边界跳过未授权数据库实现测试；本地未跳过时共 365 个测试点通过。两个工作流均由功能提交 `6160578d...` 触发并成功。

## 8. 数据库治理边界

| 项 | 状态 | 本次执行 |
| --- | --- | --- |
| GD-06 | DEFER | 未实施 |
| GD-07 | HOLD | 未实施 |
| G0 / Design Gate | HOLD | 未实施 |
| B1 / B2 / B3 | NOT AUTHORIZED | 未实施 |
| ORM 模型 / Alembic Migration | NOT AUTHORIZED | 未新增、未修改 |
| DDL / DML | NOT AUTHORIZED | 未执行 |
| `alembic upgrade/downgrade` | NOT AUTHORIZED | 未执行 |
| PostgreSQL 连接 | NOT AUTHORIZED | 未连接；测试仅注入配置，不访问业务库 |
| RLS / 角色变更 | NOT AUTHORIZED | 未执行 |
| 九张业务表读写 | NOT AUTHORIZED | 未触碰 |
| 已验收模块重构 | NOT AUTHORIZED | 未重构；仅注册 schedule 路由/仓储并追加前端代码 |

本模块只使用进程内 `InMemoryScheduleRepository`，不引入持久化。

## 9. 已知限制

- 无真实鉴权/RBAC，权限码仅用于菜单与页面展示。
- 服务重启后施工计划数据全部丢失。
- WBS 只读，不在施工计划中维护 WBS 主数据。
- CPM 为演示级实现，不替代专业进度软件的资源约束优化。
- 偏差与风险以当前任务日期、完成度和基准为输入，不接现场实际采集系统。
- 基准快照、变更影响、事件历史均保存在内存中。
- 前端无文件导出与离线缓存。

## 10. 验收结论

P1-SCHEDULE-001 后端、前端、专项测试与既有回归均已完成并推送 `main`。功能提交对应的前端 CI 与后端 CI 全部成功，数据库治理红线与 InMemory/只读关联边界未被突破。施工计划与关键线路模块按 12 个前端分区交付。

## 11. P1-SCHEDULE-001-FIX-01：计划列表状态筛选修复

### 11.1 缺陷与修复

- 缺陷：前端计划列表已传递 `status`，但 `/plans` 接口未接收该参数，`InMemoryScheduleRepository.list_plans()` 也只实现 `search`，导致页面状态筛选结果不变。
- 修复提交：`1d4afbced4e1718dc6381161d90a2a160292dc75`
- 修复范围仅涉及状态筛选贯通，未重构其它模块，未改变前端现有请求方式与交互。

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | `ScheduleRepository.list_plans()` 增加关键字参数 `status: str | None = None`；`InMemoryScheduleRepository.list_plans()` 在搜索、项目隔离与排序保持不变的前提下按状态过滤 |
| `apps/api/app/api/schedule.py` | `GET /plans` 新增查询参数 `status`，使用 `Literal` 限定六个合法计划状态，传递给 Repository；非法值由 FastAPI 返回 422 |
| `apps/api/tests/test_schedule.py` | 新增 2 个真实 API/TestClient 测试，覆盖多状态、无筛选、draft/published 筛选、status+search、status+分页、422、跨项目隔离 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 新增状态切换触发请求与列表结果断言；新增真实 API Client 请求 URL 契约测试，验证 `status=published` 正确进入 query string |

计划状态合法值：`draft`、`pending_review`、`approved`、`rejected`、`published`、`archived`。未传 `status` 时返回全部状态；传入合法状态时仅返回对应状态计划。

### 11.2 本地验证

```powershell
$env:PATH = "D:\construction\apps\api\.venv\Scripts;$env:PATH"
pytest -q tests/test_schedule.py                      # 46 passed
ruff check app tests/test_schedule.py                  # All checks passed!
mypy app tests/test_schedule.py                       # Success: no issues found in 44 source files
pytest -q                                             # 367 个测试点全部通过，退出码 0

$env:PATH = "C:\Users\Administrator\.trae-cn\binaries\node\versions\26.14.0;$env:PATH"
npm test -- tests/components/schedule-workspace.test.tsx  # 19 passed
npm test                                                  # Test Files 19 passed, Tests 195 passed
npm run lint                                              # No ESLint warnings or errors
npm run typecheck                                         # exit 0
npm run build                                             # exit 0，/schedule 静态生成成功
```

前端本地构建前清理了陈旧 `.next` 生成目录；未在 ESLint、TypeScript 或生产构建阶段发现源码错误。

### 11.3 CI 核验

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| frontend-ci | `49738481483` | `1d4afbced4e1718dc6381161d90a2a160292dc75` | `web-check` (`153221217615`) | success（19 files / 195 tests；ESLint、TypeScript、Next build 通过） |
| backend-ci | `49738481526` | `1d4afbced4e1718dc6381161d90a2a160292dc75` | `api-test` (`153221218576`) | success（353 passed, 1 warning；Ruff/Mypy 通过） |
| backend-ci | `49738481526` | `1d4afbced4e1718dc6381161d90a2a160292dc75` | `worker-test` (`153221218387`) | success |
| backend-ci | `49738481526` | `1d4afbced4e1718dc6381161d90a2a160292dc75` | `compose-validate` (`153221218035`) | success |

CI 的 API 测试继续按既定边界跳过未授权数据库实现测试；本地未跳过时共 367 个测试点通过。前后端 CI 均由修复提交 `1d4afbced...` 触发并成功。

### 11.4 边界复核

本次修复继续使用 `InMemoryScheduleRepository`，未引入 ORM、Alembic、DDL、DML 或 PostgreSQL 连接；未修改 WBS Repository；未改变 GD-06=DEFER、GD-07=HOLD、G0/Design Gate=HOLD、B1/B2/B3=NOT AUTHORIZED 等治理状态；未删除或回滚已有提交。状态筛选已通过 API 层 TestClient 测试与前端真实 API Client 契约测试验证，服务重启后数据丢失的限制保持不变。
