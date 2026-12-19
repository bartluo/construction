# P1-INTEGRATION-009 工程试验检测与施工日志双向联动交付报告

## 一、基线

- 用户指定基线：`3b797d14d8c9944bfafda061d13746c248042b28`
- 执行前已 `git fetch origin`；推送前 `origin/main` 与本地 HEAD 一致，实际基线即上述 SHA。
- 分支：`main`
- 上一阶段 P1-INTEGRATION-008 已由负责人批准关闭，本阶段未改写其交付内容。

## 二、提交

- 功能提交 SHA：`ddb6a7c27c19818bd5791648dcccd51c6256d0ef`
- 功能提交信息：`feat(integration): link testing samples with site logs`
- 报告提交：本文件所在提交（`docs(reports): add testing site log integration report`）。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_009_REPORT.md` 为准。

## 三、修改文件清单

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/site_log.py` | 新增 `SiteLogTestingSample`、`TestingSampleLookup`；`SiteLogDetail.testing_samples`；详情锁外装配并深拷贝 |
| `apps/api/app/modules/testing.py` | 取样关联校验在 Lookup 缺失时明确失败；关联校验改用施工日志原始快照，避免锁环 |
| `apps/api/app/main.py` | 新增 `build_testing_sample_lookup(app)`；装配到施工日志仓储；Testing 侧使用 `get_raw_log` |
| `apps/api/tests/test_site_log_testing_link.py` | 新增 15 项真实仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/site-log-api.ts` | 新增 `SiteLogTestingSample` 类型与 `SiteLog.testing_samples` 字段 |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 施工日志详情新增「试验检测记录」表格、空状态、状态文案与来源跳转 |
| `apps/web/src/app/(app)/testing/sections.tsx` | 取样管理支持来源样品高亮与提示 |
| `apps/web/src/app/(app)/testing/testing-workspace.tsx` | 支持 `section` / `sampleId` 深链定位 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 新增 5 项前端专项测试 |
| `apps/web/tests/components/progress-workspace.test.tsx` | 同步新增字段的类型夹具，保持既有测试通过 |

合计 10 个文件（含新增测试文件），功能提交 `691 insertions(+), 21 deletions(-)`。

## 四、反向查询设计

- 新增只读摘要 `SiteLogTestingSample`，字段包含：`sample_id`、`sample_no`、`sample_date`、`sample_name`、`specification`、`batch_no`、`sample_quantity`、`unit`、`sample_location`、`material_id`、`procurement_order_id`、`status`、`sample_note`。
- `SiteLogDetail` 增加只读 `testing_samples` 字段，默认为空列表；施工日志路径、请求结构与状态流转未变。
- `main.py` 中 `build_testing_sample_lookup(app)` 延迟解析 `app.state.testing_repository`，仅调用 `testing_repository.list_samples(project_id)`，并严格按 `sample.site_log_id == site_log_id` 精确筛选。
- 不使用日期、地点、材料名称等自由文本推断关联；不将未关联日志的取样记录归属到某一天。
- 摘要按当前仓储实时计算，无长期缓存。取样记录关联、改绑、解除、更新或删除后，下次施工日志详情查询立即反映最新状态。
- 不修改取样记录、检测委托单、检测报告、不合格处理记录；不自动创建委托单/报告，不自动推进样品状态或生成检测结论；摘要不表示检测合格证明。

## 五、锁安全说明

- `InMemorySiteLogRepository._detail()` 在锁外执行；仓储先在锁内取得施工日志快照并释放锁，再回调 Testing Lookup。
- Testing 侧 `_check_site_log()` 使用 `get_raw_log(project_id, log_id)`，只读取原始日志快照，不触发施工日志详情回调，避免递归锁环。
- Testing `list_samples()` 返回独立副本；Lookup 构造摘要后再次 `model_copy(deep=True)`，外部修改摘要不能污染仓储。
- SiteLog 锁内未调用 Testing Lookup；Testing 锁内未调用 SiteLog Lookup；不存在双仓储锁嵌套。
- Lookup 不可用时，关联施工日志明确失败，不静默接受未验证关联。
- 并发取样更新与施工日志详情读取专项测试使用 `ThreadPoolExecutor(12)`、`Barrier(12)` 与 10 秒超时保护，通过。

## 六、专项测试

### 后端（15 项，全部通过）

文件：`apps/api/tests/test_site_log_testing_link.py`，使用真实 `InMemorySiteLogRepository`、`InMemoryTestingRepository`、`create_app()`，无 Mock 替代主流程。

1. 真实仓储与 Lookup 装配正确。
2. 同项目取样记录成功关联施工日志。
3. 施工日志详情反向查询关联取样记录。
4. 一条施工日志关联多条取样记录。
5. 多条施工日志的取样记录不会混淆。
6. 未关联日志的取样记录不会被展示。
7. 跨项目日志和取样记录严格隔离。
8. 修改日志关联后旧摘要消失、新摘要出现。
9. 解除关联后摘要消失。
10. 更新取样信息后摘要同步更新。
11. 不修改检测委托单、报告及不合格处理记录。
12. 并发取样记录更新与施工日志详情读取无死锁。
13. 返回摘要为独立深拷贝。
14. 不存在的施工日志不能被关联。
15. Lookup 不可用时不会静默接受未验证关联。

### 前端（5 项，全部通过）

文件：`apps/web/tests/components/site-logs-workspace.test.tsx`

1. 施工日志详情展示关联取样记录。
2. 多条记录展示并使用检测模块状态文案。
3. 无关联记录时展示明确空状态。
4. 加载失败时展示真实错误，不伪装为空数据。
5. 「查看取样记录」入口跳转检测模块取样管理并携带样品 ID。

前端详情表格展示：样品编号、取样日期、样品名称、规格型号、批次、取样数量、取样地点、样品状态、关联材料/采购单、备注；有关联材料或采购单时显示具体值。状态映射沿用检测模块：`draft→草稿`、`sampled→已取样`、`submitted→已送检`、`testing→检测中`、`reported→已报告`、`cancelled→已取消`、`returned→已退回`。

## 七、全量验证结果

| 项目 | 本地结果 | GitHub Actions 结果 |
| --- | --- | --- |
| 后端新增专项测试 | 15 passed | 包含在 api-test 全量中 |
| `tests/test_site_log.py` + `tests/test_testing.py` + 联动回归 | 133 passed | 包含在 api-test 全量中 |
| 后端全量 pytest（排除 `test_b1_database.py`、`test_health.py`、`test_infra_connections.py`） | 747 passed | api-test：`754 passed`（含 PostgreSQL/Redis 服务用例，仅排除 `test_b1_database.py`） |
| Ruff | All checks passed | All checks passed |
| Mypy | Success: no issues found in 58 source files | Success: no issues found in 58 source files |
| 前端全量 Vitest | 328 passed（26 个文件） | 328 passed（26 个文件） |
| ESLint | No ESLint warnings or errors | No ESLint warnings or errors |
| TypeScript type check | 通过 | 通过 |
| Next.js production build | 通过 | 通过 |

说明：本地未启动 PostgreSQL/Redis 服务，因此 3 项真实连通性用例在本地失败（health readiness、PostgreSQL select、Redis ping）；CI 使用 workflow 提供的服务后全部通过。本地构建曾受上次构建残留的 `.next/standalone` 符号链接影响，清理生成缓存后重新构建通过；CI 为干净工作区，构建直接通过。

## 八、GitHub Actions 实际结果

| Workflow | Run ID | 结果 | Job 结果 |
| --- | --- | --- | --- |
| backend-ci | `50472616755` | success | `worker-test` success、`api-test` success、`compose-validate` success |
| frontend-ci | `50472616736` | success | `web-check` success |

以上 Run 均对应功能提交 `ddb6a7c`，CI 结果来自 GitHub Actions 实际返回。前端 CI 存在既有测试 `act(...)` 警告及 Node.js 20 弃用注解，但所有 job 结论为 success。

## 九、治理边界确认

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务数据库表；未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作。
- 未改变 GD-06 = DEFER、GD-07 = HOLD、G0 = HOLD、B1/B2/B3 = NOT AUTHORIZED 的治理状态。
- 未修改已验收关闭的其他业务模块。
- 未自动生成检测报告、未伪造检测结论、未自动推进样品/委托单/报告状态。
- 取样记录仅作现场取样追溯，不作为检测合格证明。

## 十、未完成事项及风险

- 无未完成功能项。
- 风险提示：当前为 InMemory 实现，服务重启后施工日志与试验检测数据丢失；该限制为既有架构约束，本阶段未改变。
- 施工日志详情每次请求实时扫描当前项目取样记录；若未来改为持久化仓储，需重新评估跨仓储查询性能与索引策略。
- 完成推送后等待负责人验收，不自行宣布阶段正式关闭。
