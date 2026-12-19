# P1-INTEGRATION-011 安全隐患整改与施工日志证据联动实施报告

## 一、基线

- 用户指定基线：`2083ede14999962f6110c869d698577f2a91db83`
- 执行前已执行 `git fetch origin`；确认 `origin/main` 与指定基线一致，分支为 `main`，实际基线即上述 SHA。
- 推送前再次执行 `git fetch origin`，远程 HEAD 未发生变化，未被新提交覆盖。

## 二、提交

- 功能提交 SHA：`d999633dae56241aaab82002bbd397ff4731206f`
- 功能提交信息：`feat(integration): link safety issues with site logs`
- 功能提交已推送：`2083ede..d999633 main -> main`
- 报告提交：本文件所在提交，信息为 `docs(reports): add safety issue site log integration report`。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_011_REPORT.md` 为准；自引用 SHA 无法写入其自身文件，交付回复中提供实际值。

## 三、修改文件清单

功能提交包含 11 个文件，1032 行新增、4 行删除：

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/safety.py` | 仓储协议与 InMemory 实现新增 `list_raw_issues`、`list_raw_rectifications`、`list_raw_reviews` 只读快照接口；仅深拷贝，不触发逾期同步，不修改任何记录 |
| `apps/api/app/modules/site_log.py` | 新增 `SiteLogSafetyIssue` 只读摘要模型；`SiteLogDetail.safety_issues` 只读列表；新增 `SiteLogSafetyIssueLookup` 协议；`_detail()` 在 SiteLog 锁外装配并按 `issue_id` 去重、深拷贝 |
| `apps/api/app/main.py` | 新增 `build_site_log_safety_issue_lookup(app)`：按显式关系链装配只读摘要，返回 `SiteLogSafetyIssueLookup` 协议实例 |
| `apps/api/tests/test_site_log_safety_issue_link.py` | 新增 15 项真实 InMemory 仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/api-client.ts` | 新增 `SiteLogSafetyIssue` 接口类型，字段与后端一一对应 |
| `apps/web/src/lib/site-log-api.ts` | 重新导出 `SiteLogSafetyIssue`；`SiteLog` 增加可选 `safety_issues`，`SiteLogDetail` 增加 `safety_issues` |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 施工日志详情新增「安全隐患与整改进展」区域：单条/多条、空状态、真实加载错误、隐患类型/严重程度/状态与整改/复查状态文案与徽章 |
| `apps/web/src/app/(app)/safety/safety-workspace.tsx` | 支持 `?issueId=` 深链，优先定位隐患详情，其次回退 `?inspectionId=` |
| `apps/web/src/app/(app)/safety/inspections-issues-sections.tsx` | 隐患详情新增「来源检查」入口，展示来源检查编号，并在该检查有显式 `site_log_id` 时提供携带 `projectId + logId` 的施工日志入口与日志摘要 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 新增 7 项专项测试：单条、整改状态与复查结果、多条、空状态、加载失败、检查与隐患跳转、项目切换隔离 |
| `apps/web/tests/components/safety-workspace.test.tsx` | 新增 1 项专项测试：`issueId` 深链直接定位隐患详情并展示来源施工日志入口 |

本报告另新增 `docs/reports/P1_INTEGRATION_011_REPORT.md`。

## 四、关联模型和查询设计

- 完全复用既有显式关系链：`SiteLog → Inspection（site_log_id）→ SafetyIssue（inspection_id）→ Rectification / Review`。
- 不使用日期、位置、标题、责任人或任何自由文本推断关联；专项测试中专门构造日期/地点/文本相同但未显式关联的数据，验证不会被纳入。
- 只使用真实存在的字段：隐患侧 `code`、`title`、`type`、`severity`、`location`、`responsible_unit`、`responsible_person`、`rectification_deadline`、`status`；整改侧 `code`、`status`、`completed_at`、`completion_description`；复查侧 `code`、`result`、`reviewed_at`、`opinion`。
- `Rectification` 与 `Review` 均可能多条，按 `(created_at, id)` 取最新一条作为当前进展；未虚构 `updated_at`（`Review` 模型无该字段）。
- 严格项目隔离：检查、隐患、整改、复查均以请求项目的 `project_id` 查询；跨项目记录不会进入摘要。
- 摘要按 `issue_id` 去重，`_detail()` 与 Lookup 双重去重，注入重复 Lookup 数据时也仅保留一条。
- 查询为只读：不自动创建隐患、不自动推进整改或复查、不改变隐患状态、不改变施工日志状态、不修改已完成记录。

## 五、跨仓储锁安全设计

- `InMemorySiteLogRepository._detail()` 先在锁内取得本地日志深拷贝快照，释放锁后调用 Safety Lookup；SiteLog 锁内不调用 Safety Lookup。
- Safety 侧只提供 raw 只读快照接口，不回调 SiteLog 详情；不存在 SiteLog 锁与 Safety 锁嵌套。
- 新增 raw 快照接口仅做 `_copy` 深拷贝，不使用会触发 `_sync_overdue()` 逾期同步的 `list_issues()`，保证“查询不修改原始数据”。
- Lookup 构造摘要后再次 `model_copy(deep=True)`；返回给外部的每条摘要均为独立深拷贝，外部修改不会污染仓储。
- Lookup 缺失时返回空列表，不影响日志详情其它区域；专项并发测试覆盖并发读取，未发生死锁。

## 六、专项测试结果

### 后端（15 项，全部通过）

文件：`apps/api/tests/test_site_log_safety_issue_link.py`，使用真实 InMemory 仓储与真实 `create_app()`，主流程无 Mock 替代。

1. 真实仓储与 raw 只读快照接口已装配。
2. 单条隐患摘要字段完整。
3. 一条施工日志关联多次检查、多个隐患。
4. 重复 Lookup 数据按 `issue_id` 去重。
5. 未显式关联检查的隐患被排除。
6. 项目隔离：其他项目隐患不进入摘要。
7. 解除检查与日志关联后摘要消失。
8. 隐患状态变化实时反映。
9. 整改进展变化实时反映。
10. 复查结果变化实时反映。
11. 查询摘要不修改安全隐患记录。
12. 查询摘要不修改整改与复查记录。
13. 摘要深拷贝保护。
14. 不使用日期、地点、文本推断关联。
15. Lookup 缺失时返回空且不产生错误关联；并发读取不死锁。

本地命令：`python -m pytest tests/test_site_log_safety_issue_link.py -q`，结果 `15 passed`。

### 前端（专项文件 63 项，全部通过）

- `tests/components/site-logs-workspace.test.tsx`：新增 7 项，覆盖单条、整改状态与复查结果展示、多条、空状态、加载失败、隐患与来源检查跳转、项目切换隔离。
- `tests/components/safety-workspace.test.tsx`：新增 1 项，覆盖 `?issueId=` 深链定位隐患详情，并断言来源检查 `/safety?inspectionId=in1` 与来源施工日志 `/site-logs?projectId=p1&logId=log-1` 入口及日志摘要。

本地命令：`vitest run tests/components/safety-workspace.test.tsx tests/components/site-logs-workspace.test.tsx`，结果 `2 files passed / 63 tests passed`。

## 七、全量回归结果

| 项目 | 本地真实结果 |
| --- | --- |
| 后端隐患联动专项测试 | 15 passed |
| 安全模块 + 施工日志相关测试（含 010 检查联动） | 142 passed |
| 后端全量 pytest（排除需本地 PostgreSQL/Redis 的基础设施测试文件） | 780 passed, 2 warnings |
| Ruff | All checks passed |
| Mypy | Success: no issues found in 58 source files |
| 前端全量 Vitest | 26 files passed / 345 tests passed |
| ESLint（全量 `eslint .`） | 无警告或错误 |
| TypeScript type check（`tsc --noEmit`） | 通过 |
| Next.js production build（清理 `.next` 后） | 通过 |

本地环境未启动 PostgreSQL（5442）与 Redis（6390），`test_b1_database.py`、`test_infra_connections.py` 与 readiness 健康检查因连接失败无法在本机通过，已如实区分，未标记为通过；CI 由 workflow 提供服务，以上述 GitHub Actions 结果为准。

## 八、GitHub Actions 实际结果

| Workflow | Run ID | 结论 | Job 真实结论 |
| --- | --- | --- | --- |
| backend-ci | `50496810739` | success | `api-test` success、`compose-validate` success、`worker-test` success |
| frontend-ci | `50496810744` | success | `web-check` success |

以上 Run 均对应功能提交 `d999633`。`api-test` 包含 Ruff lint、Mypy type check 与 Pytest（无数据库实现授权模式，`--ignore=tests/test_b1_database.py`）；`worker-test` 使用真实 Redis；`web-check` 包含 ESLint、TypeScript 类型检查、Vitest 与 Next.js production build。存在既有 Node.js 20 弃用注解，未影响 job 结论。

## 九、数据库边界与治理状态

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务数据库表；未执行 DDL/DML，未向任何数据库写入数据。
- 未自动创建安全隐患、未自动推进整改或复查、未改变隐患状态、未修改已完成记录。
- 未改变 GD-06 = DEFER、GD-07 = HOLD、G0 = HOLD、B1/B2/B3 = NOT AUTHORIZED 的治理状态。
- 未重复审查已关闭的 P1-INTEGRATION-001 至 010，未重写安全模块或施工日志模块。

## 十、未完成事项及已知限制

- 前端当前不存在整改详情与复查详情独立路由，因此施工日志侧仅跳转检查详情与隐患详情；整改、复查信息以只读字段直接展示在摘要表格中。
- 施工日志详情每次请求实时扫描当前项目检查与隐患记录；未来改为持久化仓储时需重新评估索引与跨仓储查询性能。
- 多次整改/复查时展示最新一条（按 `created_at`、`id` 排序），历史记录仍在安全模块隐患详情中查看。
- InMemory 实现下服务重启会丢失数据，属既有架构约束，本阶段未改变。
- 等待负责人验收，不自行宣布阶段正式关闭。
