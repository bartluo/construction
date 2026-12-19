# P1-INTEGRATION-010 安全检查记录与施工日志双向联动实施报告

## 一、基线

- 用户指定基线：`4897012d1e38af287db19932e9aa5338aa7b5e38`
- 执行前已执行 `git fetch origin --prune`；确认 `origin/main` 与指定基线一致，工作区干净，实际基线即上述 SHA。
- 推送前再次执行 `git fetch origin --prune`，远程 HEAD 未发生变化，未被新提交覆盖。
- 分支：`main`

## 二、提交

- 功能提交 SHA：`2d190381e67c1228df724d5be26920706634538c`
- 功能提交信息：`feat(integration): link safety inspections with site logs`
- 功能提交已推送：`4897012..2d19038 main -> main`
- 报告提交：本文件所在提交，信息为 `docs(reports): add safety inspection site log integration report`。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_010_REPORT.md` 为准；自引用 SHA 无法写入其自身文件，交付回复中提供实际值。

## 三、修改文件清单

功能提交包含 13 个文件，935 行新增、19 行删除：

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/safety.py` | `Inspection`、`InspectionInput`、`InspectionPatch` 增加可选 `site_log_id`；新增 `SiteLogLookup`；关联校验在锁前执行，Lookup 缺失或日志不存在/跨项目时明确拒绝 |
| `apps/api/app/modules/site_log.py` | 新增 `SiteLogSafetyInspection`、`SafetyInspectionLookup`；`SiteLogDetail.safety_inspections` 只读摘要列表；详情锁外装配并深拷贝 |
| `apps/api/app/main.py` | 新增 `build_safety_inspection_lookup(app)`；Safety 侧装配原始施工日志快照 Lookup；SiteLog 侧装配安全检查只读列表 Lookup |
| `apps/api/tests/test_site_log_safety_inspection_link.py` | 新增 17 项真实 InMemory 仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/api-client.ts` | 新增 `SiteLogSafetyInspection`；安全检查输入/补丁/详情类型增加 `site_log_id` |
| `apps/web/src/lib/site-log-api.ts` | `SiteLog` 增加 `safety_inspections`，新增 `SiteLogDetail` 并重新导出摘要类型 |
| `apps/web/src/app/(app)/safety/types.tsx` | `SafetyData` 增加 `siteLogs` |
| `apps/web/src/app/(app)/safety/safety-workspace.tsx` | 加载当前项目施工日志；读取 `?inspectionId=` 深链并等待项目就绪后定位检查详情 |
| `apps/web/src/app/(app)/safety/inspections-issues-sections.tsx` | 创建/编辑表单支持选择、回显、解除施工日志关联；详情展示来源日志并携带 `projectId`、`logId` 跳转 |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 施工日志详情新增「安全检查记录」表格、空状态、加载失败状态与安全模块状态文案/徽章 |
| `apps/web/src/app/(app)/site-logs/site-logs-workspace.tsx` | 支持 `?projectId=&logId=` 深链直接定位指定项目日志，不被项目初始化或分页列表覆盖 |
| `apps/web/tests/components/safety-workspace.test.tsx` | 新增 4 项专项测试：选择关联、详情回显/解除/跳转、关联失败真实错误、`inspectionId` 深链定位 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 新增 5 项专项测试：单条/多条摘要、空状态、加载失败、安全检查跳转、`projectId + logId` 深链定位 |

本报告另新增 `docs/reports/P1_INTEGRATION_010_REPORT.md`。

## 四、关联模型和查询设计

- `Inspection` 增加显式可选字段 `site_log_id: str | None = None`；创建和 `PATCH` 更新均支持传入，显式传 `null` 即解除关联。
- 未传 `site_log_id` 时保持原有行为；不使用检查日期、地点、检查人或任何自由文本推断关联。
- Safety 仓储通过 `SiteLogLookup` 调用 `site_log_repository.get_raw_log(project_id, log_id)`，验证日志存在且 `project_id` 一致；Lookup 缺失、Not found 或跨项目均返回 `BusinessRuleError`，不静默接受。
- `SiteLogDetail.safety_inspections` 为只读摘要，字段包含：`inspection_id`、`code`、`type`、`title`、`inspected_at`、`location`、`result`、`status`、`inspector`、`issue_count`。
- 当前 `Inspection` 模型实际没有 `status` 字段，后端以 `getattr(..., "status", None)` 输出 `null`，前端展示“无状态字段”；未凭空新增业务状态。
- `build_safety_inspection_lookup(app)` 只调用安全仓储现有只读列表接口 `list_inspections(project_id)`，严格按 `inspection.site_log_id == site_log_id` 精确筛选，并再次按当前项目隔离。
- 不修改检查结果、检查项目、状态、隐患或整改记录；不自动创建隐患、不推进整改、不改变施工日志状态。
- 摘要按请求实时计算，无长期缓存；关联修改或解除后，双方详情下次查询立即反映最新状态。

## 五、跨仓储锁安全设计

- Safety 关联校验发生在获取 Safety 锁之前；SiteLog 验证通过原始快照接口完成，不触发 SiteLog 详情回调。
- `InMemorySiteLogRepository._detail()` 先在锁内取得本地日志深拷贝快照，释放锁后再调用 Safety Lookup；SiteLog 锁内不调用 Safety Lookup。
- Safety 仓储校验施工日志时不持有 Safety 锁调用 SiteLog；不存在 SiteLog 锁与 Safety 锁嵌套。
- Lookup 构造摘要后再次 `model_copy(deep=True)`；返回给外部的每个摘要均为独立深拷贝，外部修改不会污染仓储。
- Lookup 不可用时，新建或修改关联明确失败；不影响不传关联字段的原有操作。
- 专项并发测试使用 `ThreadPoolExecutor(12)`、`Barrier(12)` 与 10 秒超时保护，覆盖并发更新检查记录与读取施工日志详情，未发生死锁。

## 六、专项测试结果

### 后端（17 项，全部通过）

文件：`apps/api/tests/test_site_log_safety_inspection_link.py`，使用真实 InMemory 仓储与真实 `create_app()`，主流程无 Mock 替代。

1. 真实仓储与 Lookup 已装配。
2. 创建同项目安全检查并关联施工日志。
3. 施工日志详情反向查询安全检查。
4. 一条施工日志关联多条安全检查。
5. 多条施工日志之间的记录隔离。
6. 未关联检查记录不出现在施工日志详情。
7. 跨项目施工日志关联被拒绝。
8. 不存在的施工日志关联被拒绝。
9. 修改关联后旧日志摘要消失、新日志摘要出现。
10. 解除关联后摘要消失。
11. 更新检查记录后摘要正确更新。
12. 查询摘要不修改原安全检查记录。
13. 查询摘要不修改安全隐患及整改记录。
14. 摘要深拷贝保护。
15. Lookup 不可用时拒绝建立关联。
16. 不使用日期、地点、检查人或文本推断关联。
17. 仅按显式 `site_log_id` 匹配。

本地命令：`python -m pytest tests/test_site_log_safety_inspection_link.py -q`，结果 `17 passed in 1.15s`。

### 前端（专项文件 55 项，全部通过）

- `tests/components/safety-workspace.test.tsx`：22 passed，其中新增 4 项覆盖创建选择、编辑回显/解除、真实错误展示、`inspectionId` 深链定位。
- `tests/components/site-logs-workspace.test.tsx`：33 passed，其中新增 5 项覆盖单条/多条摘要、空状态、加载失败、跳转安全检查、`projectId + logId` 深链定位。

本地命令：`vitest run tests/components/safety-workspace.test.tsx tests/components/site-logs-workspace.test.tsx`，结果 `2 files passed / 55 tests passed`。

## 七、全量回归结果

| 项目 | 本地真实结果 | GitHub Actions 结果 |
| --- | --- | --- |
| 后端双向联动专项测试 | 17 passed | 包含在 api-test 全量中 |
| `tests/test_safety.py` | 27 passed | 包含在 api-test 全量中 |
| 施工日志模块原有测试（含 testing/labor/equipment 联动） | 133 passed | 包含在 api-test 全量中 |
| 后端全量 pytest | 768 passed、3 failed、14 errors；3 failed 均为本地 PostgreSQL/Redis 未启动，14 errors 均为 `test_b1_database.py` 连接 localhost:5442 超时 | api-test：`Pytest (no database implementation authorized)` success |
| 后端全量 pytest（排除本地依赖文件） | 692 passed | — |
| Ruff | All checks passed | All checks passed |
| Mypy | Success: no issues found in 58 source files | Success: no issues found in 58 source files |
| 前端全量 Vitest | 337 passed（26 个文件） | 337 passed（26 个文件） |
| ESLint | 无警告或错误 | 无警告或错误 |
| TypeScript type check | 通过 | 通过 |
| Next.js production build | 通过（清理 `.next/standalone` 残留后） | 通过 |

本地全量 pytest 的 3 项失败为：`test_health.py::test_readiness_checks_real_dependencies`（503 != 200）、`test_infra_connections.py::test_real_postgresql_select_one`（WinError 1225）、`test_infra_connections.py::test_real_redis_ping_and_roundtrip`（localhost:6390 拒绝连接）。14 项 error 均为 `tests/test_b1_database.py` 连接本地 PostgreSQL `localhost:5442` 超时。上述失败已如实区分，未标记为通过；CI 使用 workflow 提供的服务，api-test、worker-test 均成功。本地构建曾受上次构建残留的 `.next/standalone` 符号链接影响，清理生成缓存后重新构建通过。

## 八、GitHub Actions 实际结果

| Workflow | Run ID | 结论 | Job 真实结论 |
| --- | --- | --- | --- |
| backend-ci | `50483279823` | success | `compose-validate` success、`api-test` success、`worker-test` success |
| frontend-ci | `50483279904` | success | `web-check` success |

以上 Run 均对应功能提交 `2d19038`，CI 结果来自 GitHub Actions 实际返回。`web-check` 包含 ESLint、TypeScript 类型检查、Vitest、Next.js production build；`api-test` 包含 Ruff、Mypy 与 Pytest（无数据库实现授权模式）；`worker-test` 使用真实 Redis。存在既有 `act(...)` 测试警告与 Node.js 20 弃用注解，但未影响 job 结论。

## 九、数据库边界与治理状态

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务数据库表；未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作；未向任何数据库写入关联数据。
- 未自动创建安全隐患、未自动推进隐患整改状态、未改变安全检查结果或检查项目、未改变施工日志状态。
- 未改变 GD-06 = DEFER、GD-07 = HOLD、G0 = HOLD、B1/B2/B3 = NOT AUTHORIZED 的治理状态。
- 未修改已验收关闭的其他业务模块，未编写与本任务无关的架构审计文档。

## 十、未完成事项及已知限制

- 无未完成功能项。
- 当前 `Inspection` 模型没有状态字段，摘要中 `status` 为 `null`，前端明确显示“无状态字段”；未虚构业务状态。
- 安全检查创建/编辑页面的施工日志下拉最多加载当前项目前 100 条日志；更大量日志的分页选择属于后续增强，不影响显式关联语义。
- 施工日志详情每次请求实时扫描当前项目安全检查记录；若未来改为持久化仓储，需要重新评估索引与跨仓储查询性能。
- InMemory 实现下服务重启会丢失关联数据，这是既有架构约束，本阶段未改变。
- 报告提交推送后需再次确认远程 HEAD 与 CI；等待负责人验收，不自行宣布阶段正式关闭。
