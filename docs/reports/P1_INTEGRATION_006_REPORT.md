# P1-INTEGRATION-006 物料使用记录与 WBS 施工任务联动

## 概述

打通「施工日志 → 物料使用记录 → 关联 WBS 施工任务 → WBS 任务详情反向查询物料使用摘要」
链路，并保留施工日志 / 工程变更 / 现场签证证据展示。

- 功能提交：`6861385`（feat(integration): link material usage with wbs tasks）
- 基线：`5536cb4cb5d7af3309b5149eefa967b596bcbe53`
- 分支：`main`

## 实现内容

### 后端

- `apps/api/app/modules/site_log.py`
  - `MaterialUseInput` 新增 `wbs_task_id: str | None`（每条物料使用记录独立关联施工任务）。
  - `MaterialUseRecord` 新增 `wbs_task_id: str | None = None`。
  - `set_material_records` 在整体写入前逐条调用既有 `_check_wbs(project_id, task_id)`：
    校验任务存在且属于当前项目；任一非法即整体拒绝，不产生部分写入。
  - 解除关联 = 该条记录提交 `wbs_task_id = null`；物料记录本身保留，日志与任务均不受影响。
- `apps/api/app/modules/wbs.py`
  - 新增只读摘要 `MaterialUsageBrief`（材料名称 / 规格 / 数量 / 单位 / 部位 / 日志编号 / 日期）。
  - `WbsTask` 新增 `material_usages: list[MaterialUsageBrief]`。
  - `InMemoryTaskRepository` 注入只读 `material_usage_lookup(project_id, task_id)`。
  - 新增 `_with_evidence`：统一叠加施工日志证据与物料使用摘要，
    `get` / `list_tasks` / `list_children` 全部使用，避免遗漏或重复嵌套。
- `apps/api/app/main.py`
  - 注入只读 `material_usage_lookup`：遍历当前项目施工日志的物料记录，
    按 `wbs_task_id` 过滤并构建摘要；仅读 `site_log_repository`，不写任何业务数据。

### 前端

- `apps/web/src/lib/site-log-api.ts`：`MaterialUseRecord` / `MaterialUseInput` 新增 `wbs_task_id`。
- `apps/web/src/lib/api-client.ts`：新增 `MaterialUsageBrief`，`WbsTask` 新增 `material_usages`。
- `apps/web/src/app/(app)/site-logs/sections.tsx`
  - 材料使用记录每行新增「关联施工任务」下拉，选项仅来自当前项目 WBS 任务（`listWbsTasks(projectId)`）。
  - 编辑回显已有 `wbs_task_id`；选择空项时显式提交 `null`（而非丢弃字段），保证真实解除关联。
  - 保存沿用真实 `setMaterialRecords` API，失败展示后端错误；WBS 任务加载失败单独提示。
- `apps/web/src/app/(app)/progress/progress-workspace.tsx`
  - 任务表新增「物料使用记录」列：展示材料名称 / 规格 / 数量单位 / 部位 / 来源日志编号与日期；
    无关联时显示「暂无物料使用记录」。
  - 保留既有施工日志、工程变更、现场签证证据列。

## 治理边界（本阶段遵守）

- 继续使用 InMemory Repository 架构，未新增 ORM、Alembic migration、数据库表，未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作；未改变 GD-06、GD-07、G0、B1、B2、B3 治理状态。
- 未删除或回滚历史数据库迁移与代码。
- 关联 WBS 任务**不**扣减库存、不生成出库 / 领料单、不修改库存与采购数量、
  不生成成本或结算数据、不修改 WBS 实际完成百分比与任务状态、不重复计入材料台账。
- 明确区分「现场使用记录」（施工日志内的物料使用记录）与「正式库存出库记录」
  （物料模块 `issues` / `requisitions` / `movements` / `receipts`），本阶段不创建后者。
- 查询限定当前项目：跨项目任务拒绝，任务详情只反查同项目日志的物料记录。

## 变更文件统计

12 个文件变更，+720 / -5（与 `git diff --stat 5536cb4 HEAD` 一致）：

```
apps/api/app/main.py                               |  31 +-
apps/api/app/modules/site_log.py                   |   5 +
apps/api/app/modules/wbs.py                        |  32 +-
apps/api/tests/test_site_log.py                    | 342 +++++++++++++++++++++
apps/web/src/app/(app)/progress/progress-workspace.tsx |  25 ++
apps/web/src/app/(app)/site-logs/sections.tsx      |  40 ++-
apps/web/src/lib/api-client.ts                     |  12 +
apps/web/src/lib/site-log-api.ts                   |   2 +
apps/web/tests/components/progress-workspace.test.tsx |  69 +++++
apps/web/tests/components/quality-workspace.test.tsx  |   1 +
apps/web/tests/components/safety-workspace.test.tsx   |   1 +
apps/web/tests/components/site-logs-workspace.test.tsx | 165 ++++++++++
```

## 测试结果

### 后端（本地）

| 项目 | 结果 |
| --- | --- |
| `tests/test_site_log.py` + `tests/test_wbs.py` | 111 passed（含新增 16 个函数 / 18 项专项断言） |
| 后端全量 `pytest` | 全部通过（`test_infra_connections.py`、`test_b1_database.py` 与 health 真实依赖用例需本机 PostgreSQL/Redis，本地无实例故跳过，非本阶段引入） |
| Ruff | 通过（All checks passed） |
| Mypy | Success: no issues found |

### 前端（本地）

| 项目 | 结果 |
| --- | --- |
| 前端全量 Vitest | 311 passed（26 个测试文件） |
| `site-logs-workspace.test.tsx` + `progress-workspace.test.tsx` | 40 passed（含新增 8 项专项测试） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### GitHub Actions（CI 实际结果）

| Workflow | Run ID | 结果 |
| --- | --- | --- |
| backend-ci | 50452608470 | success（api-test：Ruff / Mypy / Pytest；worker-test；compose-validate） |
| frontend-ci | 50452608459 | success（web-check：ESLint / TS / Vitest / Build） |

## 新增专项测试覆盖（后端）

1. 物料使用记录关联同项目 WBS 任务成功，任务详情可反查。
2. 一份日志多条物料记录分别关联。
3. 不同物料记录关联不同任务。
4. 跨项目任务拒绝（422）。
5. 不存在的任务拒绝。
6. 非法任务 ID 拒绝。
7. 修改物料记录正确维护关联（改绑 / 保持）。
8. 解除关联不删除物料记录。
9. 解除关联不删除 WBS 任务。
10. 修改一份日志不影响其他日志的物料关联。
11. 任务详情返回完整物料摘要（材料 / 规格 / 数量 / 单位 / 部位 / 日志编号 / 日期）。
12. 项目之间物料使用记录完全隔离。
13. 并发关联不丢失、不重复。
14. 任一条记录非法时整体拒绝，无部分写入。
15. 关联不改变库存余额（入库 100 后关联仍为 100）。
16. 关联不生成出库 / 领料 / 库存变动 / 入库记录。

## 新增专项测试覆盖（前端）

1. 每条物料记录可选择本项目 WBS 任务并正确回显（选项仅当前项目）。
2. 选择任务后保存携带 `wbs_task_id`。
3. 解除关联提交 `null` 而非空字符串。
4. 保存失败展示后端真实错误。
5. WBS 任务加载失败提示。
6. WBS 任务行展示物料摘要并标注来源日志。
7. 无关联显示「暂无物料使用记录」。
8. 关联物料不改变任务进度与状态（不触发进度接口）。

## 遗留事项

- 无阻塞问题。物料现场使用记录与 WBS 任务的关联及反向查询已完成。
- 关联仅作现场使用证据追溯，不触发库存、成本、结算联动；如需自动出库或成本归集，
  应在治理决策明确后另行立项。
- CI 通过不代表获得数据库授权，数据库治理状态未发生任何改变。

---

# P1-INTEGRATION-006-FIX-01：递归调用与双仓库锁顺序修复

- 基线提交：`9e50886f35c518ecece9341febfc8680f180b687`
- 修复提交：`2bebc61`（`fix(integration): prevent wbs material lookup recursion and lock inversion`）

## 问题

1. **递归调用**：WBS `get()` → `_with_evidence()` → `material_usage_lookup()` →
   `site_log_repository.list_logs()` → `_with_wbs_tasks()` → 再次调用 WBS Lookup。
   施工日志已关联 WBS 任务时形成递归。
2. **锁顺序冲突**：`set_material_records` 持有 SiteLog 仓储锁后调用 WBS 仓储校验任务；
   WBS 仓储持锁组装证据时又反向访问 SiteLog 仓储，构成锁反转。

## 修复内容

### 1. 物料反向查询改用原始只读快照

`SiteLogRepository` 协议新增两个原始读取接口：

- `list_raw_logs(project_id)`：返回当前项目全部施工日志（不含 WBS 证据，按
  `log_date`、`log_no` 降序）。
- `get_raw_log(project_id, log_id)`：返回单份原始日志（不含 WBS 证据）。

实现只读取原子替换的字典引用并做深拷贝，**不获取仓储锁、不修改任何数据**，
也不会回调 WBS Lookup。`app/main.py` 中装配改为：

| 回调 | 修复前 | 修复后 |
| --- | --- | --- |
| `site_logs_lookup` | `list_logs` | `list_raw_logs` |
| `site_log_lookup` | `get_log` | `get_raw_log` |
| `material_usage_lookup` | 遍历 `list_logs` | 遍历 `list_raw_logs` |

物料摘要只依赖日志与物料记录本身，不再经过附加 WBS 证据的日志查询。

### 2. 解除双仓库锁嵌套

`set_material_records` 改为三阶段：

1. **锁外只读校验**：校验项目、日志可写状态、物料存在性以及 WBS 任务存在性与项目归属。
2. **锁内原子写入**：全部校验已通过，一次性替换 `material_records`，失败无部分写入。
3. **锁外组装响应**：读取 WBS 证据生成 `SiteLogDetail`。

由此 SiteLog → WBS 方向只在 SiteLog 未持锁时发生；WBS → SiteLog 方向的原始读取不获取
SiteLog 锁，锁图无环。未删除任何锁，写入原子性、项目隔离与深拷贝保护保持不变。

### 3. WBS 关联校验保持严格

`_check_wbs` 在 WBS Lookup 不可用时**明确抛出** `BusinessRuleError`（422），不再静默
接受未校验的任务 ID；任务不存在或不属于当前项目同样拒绝。修复递归未绕过任何校验。

## 修改文件

| 文件 | 变更范围 |
| --- | --- |
| `apps/api/app/modules/site_log.py` | 协议与实现新增 `list_raw_logs` / `get_raw_log`；`set_material_records` 三阶段改造；`_check_wbs` 严格化 |
| `apps/api/app/main.py` | 三处仓储回调改接原始读取接口，附注释说明避免递归与锁反转 |
| `apps/api/tests/test_site_log.py` | 新增 9 项 FIX-01 回归测试（含并发超时保护） |

前端业务代码未修改。

## 新增回归测试（9 项）

| # | 测试 | 覆盖点 |
| --- | --- | --- |
| 1 | `test_task_detail_no_recursion_when_log_linked_to_task` | 已关联任务时查询详情不递归 |
| 2 | `test_multi_logs_multi_tasks_material_summary` | 多日志多任务摘要正确 |
| 3 | `test_material_summary_does_not_repeat_wbs_lookup` | 摘要查询期间 WBS Lookup 计数为 0 |
| 4 | `test_concurrent_material_link_and_task_detail_no_deadlock` | 真实 `create_app()` 装配，12 写 + 8 读并发不死锁 |
| 5 | `test_concurrent_log_list_and_task_detail_no_deadlock` | 日志列表与任务详情并发不死锁 |
| 6 | `test_concurrent_results_keep_counts_and_isolation` | 并发后数量、关联、项目隔离正确 |
| 7 | `test_link_rejected_when_wbs_lookup_unavailable` | Lookup 不可用时关联明确失败 |
| 8 | `test_raw_snapshot_does_not_carry_wbs_evidence` | 原始快照不带 WBS 证据且为深拷贝 |

并发测试统一使用 `_run_with_timeout`（`future.result(timeout=20)` +
`executor.shutdown(wait=False)`），超时即 `pytest.fail`，不会永久挂起。

## 验证结果

| 项目 | 结果 |
| --- | --- |
| FIX-01 专项（`tests/test_site_log.py` 全量，含 9 项新增） | 通过 |
| P1-006 原专项（`tests/test_site_log.py` + `tests/test_wbs.py`） | 通过 |
| 后端全量 pytest（排除需真实 DB 的用例） | 通过 |
| Ruff（`ruff check app tests`，行长 ≤ 100） | All checks passed |
| Mypy（`mypy app`） | Success: no issues found in 58 source files |
| 前端全量 Vitest | 26 files / 311 tests passed |
| ESLint（`next lint`） | No ESLint warnings or errors |
| TypeScript（`tsc --noEmit`） | 通过 |
| Next.js production build | 成功 |

## CI

| Workflow | Run ID | 状态 |
| --- | --- | --- |
| backend-ci | 50457091846 | success |
| frontend-ci | — | 本次提交未改动 `apps/web/**` 等触发路径，按 `paths` 规则未触发；本地已执行 Vitest / ESLint / TS / Build 全部通过 |

## 治理边界确认

- 仍使用 InMemory Repository；未新增 ORM、Alembic migration 或数据库表，未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作。
- GD-06、GD-07、G0、B1、B2、B3 状态未改变。
- 未自动扣减库存，未生成出库、领料或库存变动记录。
- 未修改成本、结算、WBS 进度或任务状态。
- 前端交互与业务流程未改变。

---

# FIX-02：原始日志快照并发安全

- 提交：`7d87692`（`fix(integration): make raw site log snapshots concurrency-safe`）
- 基线：`67e46a6aeabfa73e00723c749fe6db88c7f024c5`（FIX-01 完成点）
- 分支：`main`

## 问题

FIX-01 为避免双仓储锁反转，将 `list_raw_logs()` / `get_raw_log()` 改为不获取仓储锁的
「无锁读取」。但日志字典与 `SiteLog` 对象仍会被并发写入修改：字典迭代期间可能被改动、
深拷贝期间对象字段可能被替换，导致快照字段混搭、结果无一致性保证。Python 字典读取的
原子性不等于业务对象快照的线程安全。

## 实现（方案 B：统一锁顺序）

不采用「独立快照锁 + 写入额外维护快照」的方案 A（双锁不互斥、且存在业务写成功而快照未
更新的风险），改用方案 B，让原始快照读取重新获得可靠同步保护：

- `list_raw_logs()` / `get_raw_log()` 重新在仓储业务主锁 `_lock` 内完成项目校验、字典
  读取、排序与深拷贝，与业务写入严格互斥，深拷贝期间对象不会被并发修改。
- 全面核查 `InMemorySiteLogRepository` 中所有跨仓储回调点（WBS / 物料 / 设备 / 质量 /
  安全 Lookup），统一改为在 `_lock` 之外发起：
  - 新增 `_locked()` 在锁内返回日志深拷贝；新增 `_detail()` 在锁外组装 `SiteLogDetail`
    并回调 WBS。
  - `list_logs` / `get_log` / `link_wbs_tasks` / `unlink_wbs_task` / `create_log` /
    `update_log` / 状态流转 / 施工内容 / 人员设备 / 物料 / 质量安全 / 协同 / 附件等
    全部改为「锁内纯本地读写 + 锁外 WBS 校验与响应组装」。
- 锁图无环：WBS 持锁调用本仓储原始快照（获取 `_lock`）时，不存在任何持有 `_lock`
  并反向等待 WBS 锁的路径，故不产生锁反转或死锁；同时原始快照与写入共用 `_lock`，
  一致性有保证。

## 并发测试（新增 10 项，均含超时保护，使用真实 Repository / `create_app()`）

| # | 测试 | 覆盖 |
| --- | --- | --- |
| 1 | `test_snapshot_reads_stable_while_creating_logs` | 多线程新增日志 + 读快照，无字典迭代异常 |
| 2 | `test_snapshot_not_torn_by_concurrent_material_replacement` | 确定性交错：深拷贝期间整批替换物料，快照仍是替换前完整状态、无字段混搭 |
| 3 | `test_snapshot_fields_consistent_while_updating_materials` | 多线程修改物料记录，快照字段一致 |
| 4 | `test_snapshot_complete_while_status_and_attachments_change` | 多线程修改状态/附件，快照完整 |
| 5 | `test_snapshot_fully_isolated_from_internal_objects` | 快照对象与仓储内部对象完全隔离 |
| 6 | `test_snapshot_stable_during_mixed_concurrent_operations` | 并发新增/修改/删除期间快照稳定 |
| 7 | `test_concurrent_snapshot_read_and_log_writes_no_deadlock` | 快照读取与日志写入并发不死锁 |
| 8 | `test_concurrent_snapshot_heavy_task_detail_no_deadlock` | 施工日志列表与 WBS 任务详情并发不死锁 |
| 9 | `test_concurrent_snapshot_matches_stored_materials` | 并发后 WBS 物料摘要与真实物料记录一致 |
| 10 | `test_concurrent_snapshots_keep_project_isolation` | 多项目并发时快照严格项目隔离 |

测试 2 做了修复前/修复后对照：在当前实现下通过；仅回退 `site_log.py` 至 FIX-01 基线后
该用例稳定失败（快照读到替换后的 `['钢筋B', '混凝土B']`），证明用例能真实复现无锁读取
的数据竞争。其余并发用例统一使用超时机制（`future.result(timeout)` / `join(timeout)`），
超时即 `pytest.fail`，不会永久挂起。

## 验证结果

| 项目 | 结果 |
| --- | --- |
| FIX-02 快照专项（`-k snapshot`，10 项） | 通过 |
| 修复前对照（测试 2 回退基线应失败） | 符合预期（失败） |
| FIX-01 全部回归 + P1-006 原专项（`test_site_log.py` + `test_wbs.py`） | 通过（129 项） |
| 后端全量 pytest（排除需真实 DB 的用例） | 通过（298 项） |
| Ruff（`ruff check app tests`） | All checks passed |
| Mypy（`mypy app`） | Success: no issues found in 58 source files |
| 前端全量 Vitest | 26 files / 311 tests passed |
| ESLint（`next lint`） | No ESLint warnings or errors |
| TypeScript（`tsc --noEmit`） | 通过 |
| Next.js production build | 成功 |

## CI

| Workflow | Run ID | 状态 |
| --- | --- | --- |
| backend-ci | 50462586535 | success |
| frontend-ci | — | 本次提交未改动 `apps/web/**` 等触发路径，按 `paths` 规则未触发；本地已执行 Vitest / ESLint / TS / Build 全部通过 |

## 治理边界确认

- 仍使用 InMemory Repository；未新增 ORM、Alembic migration 或数据库表，未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作。
- GD-06、GD-07、G0、B1、B2、B3 状态未改变。
- 未自动扣减库存，未生成出库、领料或库存变动记录。
- 未修改成本、结算、WBS 进度或任务状态。
- 前端交互与业务流程未改变。

本阶段实现与验证已完成，等待负责人最终验收，不自行宣布关闭阶段。
