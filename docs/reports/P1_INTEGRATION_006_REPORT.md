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
