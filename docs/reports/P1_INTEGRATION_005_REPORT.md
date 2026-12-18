# P1-INTEGRATION-005 工程变更与 WBS 施工进度证据联动

## 概述

本阶段建立工程变更、现场签证与 WBS 施工进度历史之间的可追溯证据关系，打通
「工程变更 / 现场签证 → 关联 WBS 施工任务 → 施工进度填报 → 进度历史保留变更证据」链路。

- 功能提交：`9b19da8`（feat(integration): link wbs progress with change evidence）
- 基线：`b0664a9c2f8ebb0b0354cd9169fae7ef840ba7c2`
- 分支：`main`

## 实现内容

### 后端

- `apps/api/app/modules/wbs.py`
  - `ProgressInput` 新增 `change_record_ids: list[str]`、`visit_record_ids: list[str]`
    （本次进度填报关联的工程变更 / 现场签证，证据追溯，不代表已批准或已实施）。
  - `ProgressRecord` 新增 `change_record_ids` / `visit_record_ids` 与只读证据摘要
    `change_records: list[ChangeEvidenceBrief]`、`visit_records: list[VisitEvidenceBrief]`。
  - 新增 `ChangeEvidenceBrief`（编号 / 标题 / 变更类型 / 状态）、`VisitEvidenceBrief`
    （编号 / 事件类型 / 事件描述 / 状态）模型。
  - `InMemoryTaskRepository` 注入只读 `change_lookup` / `visit_lookup`（仅单条查询，只读调用
    change 模块 Repository，不修改其状态）。
  - 新增 `_check_change_evidence`：关联前完成全部校验（全部存在 + 同项目 + 无重复），
    任一失败整体拒绝，不留部分关联或部分进度历史。
  - 新增 `_change_briefs` / `_visit_briefs`：由关联 ID 生成只读证据摘要（含状态，保留真实
    状态含义，草稿 / 审批中不会被描述为已批准）。
  - `record_progress`：写入前校验 `data.change_record_ids` 与 `data.visit_record_ids`，
    通过后传入 `_append_history` 固化证据。
  - `_append_history`：历史记录写入时固化变更 / 签证证据快照，不可被后续填报覆盖。
  - `history`：返回时保留写入时证据，若当时未取到则按当前可读摘要重建，历史永不覆盖。
- `apps/api/app/main.py`
  - `task_repository` 注入只读 `change_lookup` / `visit_lookup`（延迟取
    `change_repository.get_change` / `get_visit`，只读，不修改 change 模块）。

### 前端

- `apps/web/src/lib/api-client.ts`
  - `ProgressUpdateInput` 新增 `change_record_ids?: string[]`、`visit_record_ids?: string[]`。
  - `ProgressRecord` 新增 `change_record_ids` / `visit_record_ids` / `change_records` /
    `visit_records` 与对应摘要接口 `ChangeEvidenceBrief` / `VisitEvidenceBrief`。
- `apps/web/src/app/(app)/progress/progress-workspace.tsx`
  - 进度填报表单新增「关联工程变更 / 现场签证」多选区域（仅加载当前项目变更与签证）。
  - 提交时携带 `change_record_ids` / `visit_record_ids`，成功后刷新真实数据。
  - 进度调整历史表新增「工程变更证据」列：展示编号 / 标题 / 类型 / 状态摘要；
    无关联时明确显示「无关联变更」。
  - 保留既有「关联日志证据」列与施工日志关联功能，未破坏 P1-INTEGRATION-004。

## 治理边界（本阶段遵守）

- 继续使用 InMemory Repository 架构，未新增 ORM、Alembic migration、数据库表。
- 未执行任何 DDL/DML，未连接业务 PostgreSQL 执行写操作。
- 未引入未经批准的正式身份授权。
- 未改变 GD-06、GD-07、G0、B1、B2、B3 治理状态。
- 未删除或回滚历史数据库迁移。
- 关联工程变更**不**自动修改 WBS 实际完成百分比、任务状态、计划工期、计划工程量或
  确认工程量；不自动生成结算金额或支付申请；不自动批准工程变更或现场签证；
  不绕过现有审批和授权流程。
- 进度历史一旦写入不可被后续填报覆盖；跨项目、不存在、重复变更 / 签证均被拒绝。
- 工程变更关联仅作证据追溯，不代表变更已批准或已实施（草稿 / 审批中状态保留真实含义）。

## 证据关联与历史不可覆盖的验证方式

- 每次实际进度变更写入独立 `ProgressRecord`，含变更前后百分比、状态、实际起止、时间、
  进度说明、关联工程变更 / 签证摘要与 ID。
- `test_later_progress_does_not_overwrite_change_evidence`：两次填报（30%→60%），
  首条保留变更 BG-001，第二条无关联；各自证据互不覆盖。
- `test_change_status_change_does_not_overwrite_snapshot`：关联草稿变更 → 提交进度 →
  单据提交 / 批准 → 历史快照仍保留填报时的 `draft` 状态。
- `test_history_query_returns_complete_change_summary`：历史返回完整编号 / 标题 / 类型 / 状态。
- `test_concurrent_progress_appends_without_loss`：10 次并发追加全部保留，无丢失。
- `test_progress_all_or_nothing_on_invalid_change`、`test_progress_all_or_nothing_on_cross_project_mix`：
  任一条非法时整体拒绝，不产生部分历史。

## 测试结果

### 后端（本地）

| 项目 | 结果 |
| --- | --- |
| WBS/进度模块 `tests/test_wbs.py` | 47 passed（含新增 17 项专项测试） |
| 后端全量 `pytest` | 683 passed |
| Ruff | 通过（All checks passed） |
| Mypy | Success: no issues found |

### 前端（本地）

| 项目 | 结果 |
| --- | --- |
| 前端全量 Vitest | 303 passed（26 个测试文件） |
| 施工进度工作区 `progress-workspace.test.tsx` | 19 passed（含新增 7 项专项测试） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### GitHub Actions（CI 实际结果）

| Workflow | Run ID | 结果 |
| --- | --- | --- |
| backend-ci | 50317356611 | success（api-test：Ruff / Mypy / Pytest；worker-test；compose-validate） |
| frontend-ci | 50317356465 | success（web-check：ESLint / TS / Vitest / Build；首次 Vitest 因既有 testing-workspace flaky 失败，重跑后通过） |

## 新增专项测试覆盖（后端）

1. 同项目工程变更关联成功，历史保留只读摘要。
2. 一条进度记录关联多条工程变更记录。
3. 现场签证关联成功，历史保留只读摘要。
4. 跨项目工程变更记录拒绝。
5. 不存在的工程变更记录拒绝。
6. 重复关联（同一变更重复出现）拒绝。
7. 请求体内重复 ID（签证重复）拒绝。
8. 多条记录中任意一条非法时整体拒绝。
9. 失败关联不产生部分进度历史。
10. 后续填报不覆盖原历史证据（各自保留各自证据）。
11. 变更单据状态变化不覆盖历史快照（保留填报时状态）。
12. 历史查询返回完整变更摘要（编号 / 标题 / 类型 / 状态）。
13. 没有关联变更时历史记录正常（change / visit 为空列表）。
14. 并发进度历史追加不丢失。
15. 项目之间的数据完全隔离（跨项目变更不可见、不可关联）。
16. 关联变更不自动改变任务进度和状态（仅记录证据，不触碰任务字段）。
17. 关联施工日志与工程变更证据可以同时保留。

## 新增专项测试覆盖（前端）

1. 变更记录加载与项目隔离（仅加载当前项目变更 / 签证）。
2. 多选与取消选择变更记录。
3. 提交请求携带正确的工程变更与现场签证关联 ID。
4. 历史记录展示变更证据摘要（含「无关联变更」）。
5. API 失败时错误提示正确。
6. 施工日志关联功能继续正常工作。

## 变更文件统计

6 个文件变更，+780 / -2（与 Git Compare 一致）：

```
apps/api/app/main.py                                   |  11 +
apps/api/app/modules/wbs.py                            | 118 +++++++-
apps/api/tests/test_wbs.py                             | 314 +++++++++++++++++++++
apps/web/src/app/(app)/progress/progress-workspace.tsx | 119 ++++++++
apps/web/src/lib/api-client.ts                         |  22 ++
apps/web/tests/components/progress-workspace.test.tsx  | 198 +++++++++++++
```

## 遗留事项

- 无阻塞问题。工程变更 / 现场签证与进度历史证据关联、历史不可覆盖追溯已完成。
- 关联工程变更仅作证据追溯，不自动同步任务进度 / 状态 / 工期 / 工程量，不自动生成
  结算或支付，不自动批准变更；如需此类自动联动应在治理决策明确后另行立项。
