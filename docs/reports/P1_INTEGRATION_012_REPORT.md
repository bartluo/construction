# P1-INTEGRATION-012 分包履约与施工日志证据联动实施报告

## 一、基线

- 用户指定基线：`d341cb6965ad34177b93a6d71ce8a5124715c140`
- 执行前已执行 `git fetch origin --prune`；确认 `origin/main` 与指定基线一致，分支为 `main`，工作区干净，实际基线即上述 SHA。
- 实施前核对了 `apps/api/app/modules/subcontract.py`、`apps/api/app/modules/site_log.py`、`apps/api/app/api/subcontract.py`、`apps/api/app/main.py`、`apps/web/src/app/(app)/subcontracts/`、`apps/web/src/app/(app)/site-logs/` 及对应 API Client、类型与测试，未臆造模型或字段。

## 二、提交

- 功能提交 SHA：`a66e1ad1612bcffbea135095edf4d42ce4b0c472`
- 功能提交信息：`feat(integration): link subcontract performance with site logs`
- 功能提交已推送：`d341cb6..a66e1ad main -> main`
- 报告提交：本文件所在提交，信息为 `docs(reports): add subcontract site log integration report`。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_012_REPORT.md` 为准；自引用 SHA 无法写入其自身文件，交付回复中提供实际值。

## 三、修改文件清单

功能提交包含 15 个文件，1574 行新增、13 行删除：

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/subcontract.py` | `RelationInput` / `RelationPatch` 新增可选 `site_log_id`（PATCH 显式传 `null` 表示解除）；`SubcontractRelation` 新增 `site_log_id`、`site_log_no`、`site_log_date`、`site_log_location`；新增只读摘要模型 `SubcontractPerformanceRecord`；新增 `SiteLogLookup` 协议；`create_relation` / `update_relation` 锁外校验施工日志并在锁内写入；新增 `relation()` 单条查询与 `list_site_log_performance()` 反向只读摘要 |
| `apps/api/app/api/subcontract.py` | 新增 `GET /projects/{project_id}/subcontracts/relations/{relation_id}`，供深链真实定位履约记录 |
| `apps/api/app/modules/site_log.py` | 新增 `SiteLogSubcontractRecord` 只读摘要模型；`SiteLogDetail.subcontract_records` 只读列表；新增 `SubcontractRecordLookup` 协议；`_detail()` 装配时按 `record_id` 去重并深拷贝 |
| `apps/api/app/main.py` | 新增 `_site_log_raw_lookup(app)`：分包侧只读校验施工日志取原始快照，不触发详情组装；新增 `build_subcontract_record_lookup(app)`：施工日志反向只读摘要；在 `create_app()` 中双向装配 |
| `apps/api/tests/test_site_log_subcontract_link.py` | 新增 15 项真实 InMemory 仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/api-client.ts` | `SubcontractRelation` 增加 `site_log_id` / `site_log_no` / `site_log_date` / `site_log_location`；`createSubcontractRelation` / `updateSubcontractRelation` 支持 `site_log_id`；新增 `getSubcontractRelation`；新增 `SiteLogSubcontractRecord` 类型 |
| `apps/web/src/lib/site-log-api.ts` | 重新导出 `SiteLogSubcontractRecord`；`SiteLogDetail` 增加 `subcontract_records` |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | 「履约范围关联」新增「来源施工日志」选择（仅当前项目日志）、编辑回显、解除关联；列表新增来源施工日志列与跳转；「履约评价与档案」新增「履约记录证据」区，展示来源施工日志只读摘要与跳转，含选项加载失败真实错误 |
| `apps/web/src/app/(app)/subcontracts/subcontract-workspace.tsx` | 支持 `?projectId=&relationId=` 深链：锁定项目、定位「履约评价与档案」并选中履约记录；区分首次赋值与真实项目切换，切换时清空深链定位 |
| `apps/web/src/app/(app)/subcontracts/types.ts` | `SectionProps` 增加 `focusRelationId` |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 施工日志详情新增「分包履约记录」区域：单条/多条、空状态、真实加载错误与无关联区分、履约状态文案、跳转分包履约记录详情 |
| `apps/web/src/app/(app)/site-logs/site-logs-workspace.tsx` | 详情类型收紧为 `SiteLogDetail` |
| `apps/web/tests/components/subcontract-site-log-link.test.tsx` | 新增 15 项前端专项测试 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 补充 `listSiteLogs` mock，隔离新增下拉框数据源 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 适配新增「分包履约记录」只读区域 |

本报告另新增 `docs/reports/P1_INTEGRATION_012_REPORT.md`。

## 四、关联模型和查询设计

- 现有分包模块无独立「履约记录」实体；最合理的关联对象是既有的 `SubcontractRelation`（分包履约范围关联）。它已具备 WBS、施工计划任务等显式证据关联模式，本阶段仅在其上增加可选的 `site_log_id`，未重构分包模块、未新增实体或字段以外的结构。
- 关联为显式外键：履约记录保存 `site_log_id`，并在校验通过后冗余保存 `site_log_no`、`site_log_date`、`site_log_location` 三个展示摘要字段。
- 创建：`RelationInput.site_log_id` 可选，未传时行为与原有完全一致。
- 编辑：`RelationPatch.site_log_id` 显式传入 `null` 表示解除关联；未传该字段保持原关联不变（`model_dump(exclude_unset=True)` 判定）。
- 校验：施工日志必须存在且属于当前项目；履约记录所属分包合同必须属于当前项目，分包单位必须存在于当前项目单位集合。跨项目、不存在、Lookup 不可用均抛出 `BusinessRuleError`（422）明确拒绝。
- 反向摘要：施工日志详情 `subcontract_records` 仅按显式 `site_log_id` 精确匹配，严格以请求项目的 `project_id` 隔离，不使用日期、地点、分包名称或自由文本推断。
- 摘要字段全部来自现有模型：`record_id`、`code`、`contract_id`、`contract_code`、`party_id`、`party_name`、`record_date`、`description`、`status`、`wbs_task_name`、`schedule_task_name`、`created_at`。
  - `status` 取所属分包单位的现有状态：履约记录本身没有独立状态机，本阶段不新增、不推进任何履约状态。
  - `record_date` 优先取显式关联日志的 `site_log_date`，否则取记录创建日期。
- 查询为只读：不确认工程量、不生成结算单或支付申请、不修改合同金额、不推进履约状态、不生成签证、不修改施工日志。

## 五、跨仓储锁安全设计

- `main.py` 装配两个只读 Lookup：
  - `_site_log_raw_lookup(app)`：分包侧校验施工日志时遍历 `site_log_repository.list_raw_logs(project_id)` 取原始快照，不调用会触发详情组装与 WBS 证据回调的 `get_log`/`detail`。
  - `build_subcontract_record_lookup(app)`：施工日志侧反向摘要调用分包仓储的纯本地只读方法 `list_site_log_performance`。
- 不允许双仓储锁嵌套：
  - 分包 `create_relation` / `update_relation` 先调用 `_site_log_brief`（本仓储锁之外）取得施工日志快照，再进入本仓储 `_lock` 完成合同/幂等校验与写入。
  - 施工日志 `_detail()` 在 SiteLog 锁内取本地日志深拷贝，释放锁后调用 Subcontract Lookup；Lookup 内部只持有分包锁，且全程纯本地读取，不回调施工日志详情。
- 返回摘要全部 `model_copy(deep=True)`；施工日志侧按 `record_id` 去重并再次深拷贝，外部修改不会污染仓储。
- 专项测试覆盖并发读取与写入（多线程混合创建、更新、读取与施工日志详情查询）不死锁，以及摘要查询不修改原始记录。

## 六、专项测试结果

### 后端（15 项，全部通过）

文件：`apps/api/tests/test_site_log_subcontract_link.py`，使用真实 InMemory 仓储与真实 `create_app()`，主流程无 Mock 替代（仅第 13 项临时将 Lookup 置空以验证拒绝路径）。

1. 同项目履约记录关联施工日志。
2. 施工日志详情反向查询履约记录。
3. 一条日志关联多条履约记录。
4. 多项目数据隔离。
5. 未关联记录不出现在摘要。
6. 不存在日志关联被拒绝。
7. 跨项目关联被拒绝。
8. 合同与履约记录所属关系校验。
9. 修改关联后旧摘要消失、新摘要出现。
10. 解除关联后摘要消失。
11. 查询摘要不修改履约记录。
12. 深拷贝保护。
13. Lookup 不可用时拒绝新建关联。
14. 并发读写不死锁。
15. 不通过日期、地点、自由文本推断关联。

本地命令：`python -m pytest tests/test_site_log_subcontract_link.py -q`，结果 `15 passed`。

### 前端（专项文件 15 项，全部通过）

文件：`apps/web/tests/components/subcontract-site-log-link.test.tsx`，使用真实工作台组件与真实分区组件，仅对 API 客户端做 fetch 层 Mock。

1. 创建履约记录时选择当前项目施工日志并提交 `site_log_id`。
2. 编辑时回显来源施工日志并可解除关联提交 `null`。
3. 履约范围列表展示来源施工日志并提供跳转。
4. 施工日志选项加载失败时展示真实错误。
5. 切换项目后施工日志选项只加载当前项目日志。
6. 履约评价与档案展示来源施工日志摘要并可跳转。
7. 履约记录未关联施工日志时展示明确空状态。
8. 深链 `?projectId=p2&relationId=relation-2` 定位到履约记录证据区。
9. 深链指定的履约记录不在当前项目时给出明确提示。
10. 施工日志展示单条分包履约记录并提供详情跳转。
11. 一条施工日志关联多条履约记录时全部展示。
12. 没有关联履约记录时展示明确空状态。
13. 分包履约摘要加载失败时展示真实错误而不是空数据。
14. 切换项目后不显示其他项目的分包履约记录。
15. 深链 `?projectId=&logId=` 定位施工日志后展示其分包履约记录。

本地命令：`vitest run tests/components/subcontract-site-log-link.test.tsx`，结果 `15 passed`。

## 七、全量回归结果

| 项目 | 本地真实结果 |
| --- | --- |
| 后端分包-施工日志联动专项测试 | 15 passed |
| 分包模块 + 施工日志模块 + 既有 010 设备联动测试 | 127 passed |
| 后端全量 pytest（排除需本地 PostgreSQL/Redis 的基础设施与 readiness 测试） | 799 passed |
| Ruff（`ruff check app tests`） | All checks passed |
| Mypy（`mypy app`） | Success: no issues found in 58 source files |
| 前端全量 Vitest | 27 files passed / 360 tests passed |
| ESLint（全量 `eslint .`） | 无警告或错误 |
| TypeScript type check（`tsc --noEmit`） | 通过 |
| Next.js production build（清理 `.next` 后） | 通过 |

本地环境未启动 PostgreSQL（5442）与 Redis（6390），`test_b1_database.py`、`test_infra_connections.py` 与 readiness 健康检查（`test_health.py::test_readiness_checks_real_dependencies`）因连接失败无法在本机通过，已如实区分并未标记为通过；CI 由 workflow 提供服务，以下述 GitHub Actions 结果为准。

## 八、GitHub Actions 实际结果

| Workflow | Run ID | 结论 | Job 真实结论 |
| --- | --- | --- | --- |
| backend-ci | `50503446764` | success | `api-test` success、`compose-validate` success、`worker-test` success |
| frontend-ci | `50503446728` | success | `web-check` success |

以上 Run 对应功能提交 `a66e1ad`。`api-test` 包含 Ruff lint、Mypy type check 与 Pytest（无数据库实现授权模式，`--ignore=tests/test_b1_database.py`），各步骤均 success；`worker-test` 使用真实 Redis，Ruff lint 与 Pytest 均 success；`compose-validate` success；`web-check` 包含 ESLint、TypeScript 类型检查、Vitest 与 Next.js production build，各步骤均 success。存在既有 Node.js 20 弃用注解，未影响 job 结论。

## 九、数据库边界与治理状态

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration 或业务数据库表；未执行 DDL/DML，未向任何数据库写入数据。
- 未自动确认工程量、未自动生成结算单或支付申请、未自动修改合同金额、未自动推进分包履约状态、未自动生成工程签证、未自动修改施工日志。
- 未改变 GD-06 = DEFER、GD-07 = HOLD、G0 = HOLD、B1/B2/B3 = NOT AUTHORIZED 的治理状态。
- 未重复审查已关闭的 P1-INTEGRATION-001 至 011，未重构分包模块或施工日志模块。

## 十、未完成事项及已知限制

- 施工日志详情的分包履约摘要为实时扫描当前项目履约记录得到；改为持久化仓储后需重新评估索引与跨仓储查询性能。
- 履约记录的 `status` 复用所属分包单位状态，因现有模型无独立履约状态机；本阶段按边界不新增状态字段。
- 分包履约详情未提供独立路由，来源施工日志摘要展示在「履约评价与档案」的「履约记录证据」区，深链通过 `?projectId=&relationId=` 定位；施工日志详情同样通过 `?projectId=&logId=` 定位。
- InMemory 实现下服务重启会丢失数据，属既有架构约束，本阶段未改变。
- 等待负责人验收，不自行宣布阶段正式关闭。
