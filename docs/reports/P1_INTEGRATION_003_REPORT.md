# P1-INTEGRATION-003 施工日志与 WBS 施工任务联动

## 概述

本阶段实现施工日志与 WBS 施工任务之间的双向证据关联，打通
「WBS 施工任务 → 现场施工记录 → 进度执行证据 → 任务历史追溯」链路。

- 功能提交：`7166f8b`（feat(integration): link site logs with wbs tasks）
- 基线：`bd521953ca2f9b1658778c1c5164b235e7fbf6c8`
- 分支：`main`

## 实现内容

### 后端

- `apps/api/app/modules/site_log.py`
  - 新增 `WbsTaskBrief` 只读摘要模型（id/code/name/level/status/planned_start/planned_end）。
  - `SiteLog` 新增 `wbs_task_ids: list[str]` 与 `wbs_tasks: list[WbsTaskBrief]`（只读摘要）。
  - `SiteLogRepository` Protocol 新增 `link_wbs_tasks` / `unlink_wbs_task`。
  - `InMemorySiteLogRepository` 实现两个方法：关联前先完成全部完整性校验（存在 + 同项目，
    复用既有 `_check_wbs`），拒绝重复关联，一次性写入，失败不留部分关联；返回前用
    `_with_wbs_tasks` 填充只读摘要。解除关联仅移除关系，不触碰原日志/任务。
- `apps/api/app/modules/wbs.py`
  - 新增 `SiteLogEvidenceBrief` 只读证据摘要（id/log_no/log_date/construction_location/title/overview/status）。
  - `WbsTask` 新增 `site_log_ids` / `site_logs`（只读证据摘要）。
  - `InMemoryTaskRepository` 注入 `site_logs_lookup`，`_with_site_logs` 按 `log.wbs_task_ids`
    动态推导任务关联的现场日志，不修改任何 WBS 进度字段。
  - 新增 `get_raw`（返回纯任务，不触发反向填充），用于打破 site_log ↔ wbs 循环引用。
- `apps/api/app/api/site_log.py`
  - 新增 `POST /site-logs/{project_id}/logs/{log_id}/wbs-tasks`（关联，请求体 `WbsLinkInput.task_ids`）。
  - 新增 `DELETE /site-logs/{project_id}/logs/{log_id}/wbs-tasks/{task_id}`（解除关联）。
- `apps/api/app/main.py`
  - `task_repository` 注入只读 `site_logs_lookup`（延迟取 `site_log_repository.list_logs`）。
  - `site_log_repository` 的 `wbs_lookup` 指向 `task_repository.get_raw`（避免递归）。

### 前端

- `apps/web/src/lib/site-log-api.ts`
  - `SiteLog` 新增 `wbs_task_ids` / `wbs_tasks`；`WbsTaskBrief` 接口。
  - 新增 `linkSiteLogWbsTasks` / `unlinkSiteLogWbsTask` API。
- `apps/web/src/lib/api-client.ts`
  - `WbsTask` 新增 `site_log_ids` / `site_logs`；`SiteLogEvidenceBrief` 接口。
- `apps/web/src/app/(app)/site-logs/sections.tsx`
  - 新增「WBS 任务关联」分区：展示已关联 WBS 任务摘要（编号/名称/层级/状态/计划起止），
    支持选择本项目 WBS 任务关联、解除关联；加载/空/错误状态完整；关联后刷新真实数据。
- `apps/web/src/app/(app)/progress/progress-workspace.tsx`
  - 任务表新增「现场日志证据」列，展示关联日志摘要（编号/日期/部位/标题/状态）。

## 治理边界（本阶段遵守）

- 继续使用 InMemory Repository 架构，未新增 ORM、Alembic migration、数据库表。
- 未执行任何 DDL/DML，未连接业务 PostgreSQL。
- 未引入未经批准的正式身份授权。
- 未修改 GD-06、GD-07、G0、B1、B2、B3 治理状态。
- 未删除或回滚历史数据库迁移及既有代码。
- 关联操作仅写 `SiteLog.wbs_task_ids`；**不**修改 WBS 计划工期、计划/目标工程量、
  完成百分比、任务完成状态，不覆盖既有进度记录/计划基线/历史事件，不绕过进度审核流程。
- 跨项目关联、不存在任务、重复关联均被拒绝；关联/解除不删除原日志或任务。

## 测试结果

### 后端（本地）

| 项目 | 结果 |
| --- | --- |
| 施工日志模块 `tests/test_site_log.py` | 48 passed（含新增 15 项联动测试） |
| WBS 模块 `tests/test_wbs.py` | 14 passed |
| 后端全量 `pytest` | 650 passed |
| Ruff | 通过 |
| Mypy | Success: no issues found in 58 source files |

### 前端（本地）

| 项目 | 结果 |
| --- | --- |
| 前端全量 Vitest | 293 passed（26 个测试文件） |
| ESLint | 通过 |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### GitHub Actions（CI 实际结果）

| Workflow | Run ID | 结果 |
| --- | --- | --- |
| backend-ci | 50302996488 | success（api-test：Ruff / Mypy / Pytest 全通过） |
| frontend-ci | 50302996425 | success（web-check：ESLint / TS / Vitest / Build 全通过） |

## 新增专项测试覆盖

1. 同项目施工日志关联 WBS 任务成功。
2. 施工日志关联多个 WBS 任务。
3. WBS 任务展示关联日志摘要。
4. 施工日志展示关联任务摘要。
5. 跨项目任务关联拒绝。
6. 不存在的任务关联拒绝。
7. 重复关联拒绝（含请求体内重复）。
8. 解除关联只影响关联关系。
9. 原施工日志内容不被修改。
10. 原 WBS 任务信息不被修改。
11. 任务计划工期不因关联而变化。
12. 任务完成百分比不因关联而变化。
13. 失败操作不产生部分关联（原子写入）。
14. 并发关联不产生重复关系。
15. 项目之间的数据完全隔离。

## 变更文件统计

13 个文件变更，+730 / -24：

```
apps/api/app/api/site_log.py                       |  20 ++
apps/api/app/main.py                               |  13 +-
apps/api/app/modules/site_log.py                   | 124 ++++++++--
apps/api/app/modules/wbs.py                        |  62 ++++-
apps/api/tests/test_site_log.py                    | 259 +++++++++++++++++++++
.../src/app/(app)/progress/progress-workspace.tsx  |  22 ++
apps/web/src/app/(app)/site-logs/sections.tsx      | 136 +++++++++++
apps/web/src/lib/api-client.ts                     |  12 +
apps/web/src/lib/site-log-api.ts                   |  27 +++
.../tests/components/progress-workspace.test.tsx   |   2 +
.../tests/components/quality-workspace.test.tsx    |   2 +
.../web/tests/components/safety-workspace.test.tsx |   2 +
.../tests/components/site-logs-workspace.test.tsx  |  73 +++++-
```

## 遗留事项

- 无阻塞问题。施工日志与 WBS 任务双向证据关联已完成，进度审核流程保持独立，
  后续如需「任务自动进度同步」或「记录完整性自动判定」应在治理决策明确后另行立项。
