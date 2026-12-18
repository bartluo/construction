# P1-INTEGRATION-004 WBS 进度填报与施工日志证据联动

## 概述

本阶段建立 WBS 进度记录与施工日志之间的可追溯证据关系，打通
「WBS 任务 → 进度填报 → 现场施工日志 → 实际进度历史」链路。

- 功能提交：`0998dec`（feat(integration): link progress records with site log evidence）
- 基线：`e0303594a3e14a6f8a42e5d938a4751392f415f9`
- 分支：`main`

## 实现内容

### 后端

- `apps/api/app/modules/wbs.py`
  - `ProgressInput` 新增 `site_log_ids: list[str]`（本次进度填报关联的施工日志）。
  - `ProgressRecord` 新增 `site_log_ids` 与 `site_logs: list[SiteLogEvidenceBrief]`（只读证据摘要）。
  - `InMemoryTaskRepository` 注入 `site_log_lookup`（只读单条日志查询）。
  - 新增 `_check_site_logs`：关联前完成全部校验（存在 + 同项目 + 无重复），任一失败整体拒绝，
    不留部分记录。
  - 新增 `_site_log_briefs`：由日志 ID 生成只读证据摘要。
  - `record_progress`：写入前校验 `data.site_log_ids`，通过后传入 `_append_history` 固化证据。
  - `_append_history`：历史记录写入时固化证据快照，不可被后续填报覆盖。
  - `history`：返回时保留原证据，若当时未取到则按当前可读摘要重建，历史永不覆盖。
- `apps/api/app/main.py`
  - `task_repository` 注入只读 `site_log_lookup`（延迟取 `site_log_repository.get_log`）。

### 前端

- `apps/web/src/lib/api-client.ts`
  - `ProgressUpdateInput` 新增 `site_log_ids?: string[]`。
  - `ProgressRecord` 新增 `site_log_ids` / `site_logs`。
- `apps/web/src/app/(app)/progress/progress-workspace.tsx`
  - 新增「填报进度」入口与内联表单：实际完成百分比、状态、进度说明、本项目施工日志多选。
  - 提交时携带 `site_log_ids`，成功后刷新真实数据。
  - 进度调整历史表新增「关联日志证据」列，展示日志编号/日期/部位/标题/状态摘要。
  - 加载项目施工日志供选择（真实 API，非静态数据）。

## 治理边界（本阶段遵守）

- 继续使用 InMemory Repository 架构，未新增 ORM、Alembic migration、数据库表。
- 未执行任何 DDL/DML，未连接业务 PostgreSQL。
- 未引入未经批准的正式身份授权。
- 未改变 GD-06、GD-07、G0、B1、B2、B3 治理状态。
- 未删除或回滚历史数据库迁移。
- 进度值仍由现有进度业务接口与业务规则决定；关联施工日志**不**改变完成百分比、任务状态，
  不自动确认 WBS 完成量，不绕过进度审核流程，草稿日志不等同于进度已确认。
- 进度历史一旦写入不可被后续填报覆盖；跨项目、不存在、重复日志均被拒绝。

## 进度历史不可覆盖的验证证据

- 每次实际进度变更写入独立 `ProgressRecord`，含变更前后百分比、状态、实际起止、时间、
  进度说明、关联日志摘要与 ID。
- `test_unlink_progress_record_keeps_task_and_log`：两次填报（25%→50%）产生两条独立历史，
  各自保留原始证据（log1 / log2），原任务与日志仍存在。
- `test_progress_record_history_preserves_evidence_overwrite`：连续三次填报
  （20%/60%/80%）产生 3 条历史，首条仍保留最初证据 log1，第二条保留 log2。
- `test_evidence_record_is_immutable_in_history`：历史记录一经写入，其证据与进度快照
  不可被后续编辑覆盖（`second[0] == first`）。

## 测试结果

### 后端（本地）

| 项目 | 结果 |
| --- | --- |
| WBS/进度模块 `tests/test_wbs.py` | 30 passed（含新增 16 项专项测试） |
| 施工日志模块 `tests/test_site_log.py` | 48 passed |
| 后端全量 `pytest` | 666 passed |
| Ruff | 通过 |
| Mypy | Success: no issues found in 58 source files |

### 前端（本地）

| 项目 | 结果 |
| --- | --- |
| 前端全量 Vitest | 295 passed（26 个测试文件） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### GitHub Actions（CI 实际结果）

| Workflow | Run ID | 结果 |
| --- | --- | --- |
| backend-ci | 50309330221 | success（api-test：Ruff / Mypy / Pytest；worker-test；compose-validate） |
| frontend-ci | 50309329968 | success（web-check：ESLint / TS / Vitest / Build） |

## 新增专项测试覆盖

1. 进度记录关联同项目施工日志成功。
2. 一条进度记录关联多条日志。
3. 跨项目日志拒绝。
4. 不存在的日志拒绝。
5. 重复关联拒绝。
6. 请求体内重复日志拒绝。
7. 失败关联不产生部分记录。
8. 解除关联不删除进度记录（历史保留原证据）。
9. 解除关联不删除施工日志。
10. 新进度记录不覆盖旧进度记录。
11. 历史记录保留原关联证据。
12. 进度历史能够返回日志摘要。
13. 关联施工日志不改变任务完成百分比。
14. 关联施工日志不改变任务状态。
15. 并发进度历史追加不丢失成功记录。
16. 并发关联不产生重复关系（原子性）。
17. 项目之间的数据完全隔离。

（另含：无日志关联历史为空、仅状态变化也关联证据。）

## 变更文件统计

6 个文件变更，+559 / -4：

```
apps/api/app/main.py                                   |   5 +
apps/api/app/modules/wbs.py                            | 102 +++++++-
apps/api/tests/test_wbs.py                             | 370 +++++++++++++++++++++++++
apps/web/src/app/(app)/progress/progress-workspace.tsx | 107 +++++++-
apps/web/src/lib/api-client.ts                         |   5 +
apps/web/tests/components/progress-workspace.test.tsx  |  96 ++++++-
```

## 遗留事项

- 无阻塞问题。进度记录与施工日志证据关联、历史不可覆盖追溯已完成。
- 进度审核流程保持独立；后续如需「任务自动进度同步」或「证据自动校验进度」应在治理决策
  明确后另行立项。
