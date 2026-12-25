# P1-INTEGRATION-032 交付报告：施工计划任务与施工日志执行证据联动

- 任务编号：`P1-INTEGRATION-032`
- 仓库：`https://github.com/bartluo/construction.git`，分支 `main`
- 功能提交：`b79085b77545db289677812f6dbd6c47a600b0b1`
- 提交信息：`feat(schedule): link construction logs as execution evidence (P1-INTEGRATION-032)`
- 性质：只读证据追溯；不改施工计划、施工日志与 CPM 的任何业务数据

## 一、实际复用的施工日志查询能力

开发前核对了施工日志模块的真实结构（`apps/api/app/modules/site_log.py`）：

| 检查项 | 结论 |
| --- | --- |
| 日志模型字段 | `SiteLog` 具备 `log_no`、`log_date`、`weekday`、`title`、`overview`、`status`、`weather`、`construction_location`、`construction_team`、`wbs_task_ids`、`events`、`created_at`，**没有“记录人”独立字段** |
| 记录人来源 | 取 `events[0].operator`（创建日志时写入的 `StatusEvent.operator`），未编造新字段 |
| WBS 关联方式 | 日志侧 `wbs_task_ids` 通过 `POST /site-logs/{project_id}/logs/{log_id}/wbs-tasks` 建立；计划任务侧为 `ScheduleTask.wbs_task_id` |
| 是否可按 `project_id + wbs_task_id` 查询 | 现有 `list_logs` 只支持 `log_date` / `status` / `search`，无按 WBS 过滤参数 |
| 复用方案 | 复用既有只读快照方法 `InMemorySiteLogRepository.list_raw_logs(project_id)`：持 `_lock` 深拷贝、不回调 WBS、不产生事件，正好避免与计划侧形成锁嵌套。**未复制施工日志模块、未新增施工日志写方法** |

计划侧只新增一个可调用协议 `SiteLogEvidenceLookup = Callable[[str], list[SiteLogEvidence]]` 作为只读证据入口，由 `apps/api/app/main.py` 用惰性闭包接入（施工日志仓储装配晚于计划仓储，故在调用时解析 `app.state.site_log_repository`）。匹配规则在计划服务内完成：同一 `project_id` 且 `log.project_id == project_id` 且 `snapshot.wbs_task_id in log.wbs_task_ids`。

## 二、接口路径与响应结构

```
GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence
```

- 无请求参数；三级归属校验：`_ensure_project`（项目存在）→ `_require_plan`（计划属于该项目）→ `_require_task`（任务属于该计划）。
- 只读 GET，无写入、无事件。
- OpenAPI 由 FastAPI 自动生成。

响应（`data`）：

```json
{
  "project_id": "p1",
  "plan_id": "plan-1",
  "plan_code": "PLAN-1",
  "plan_name": "主体施工计划",
  "plan_status": "published",
  "task_id": "task-1",
  "task_code": "T-01",
  "task_name": "基础开挖",
  "task_status": "in_progress",
  "wbs_task_id": "wbs-1",
  "wbs_task_code": "3.1",
  "wbs_task_name": "主体结构",
  "log_count": 2,
  "has_logs": true,
  "logs": [
    {
      "log_id": "sl-...",
      "log_no": "LOG-0002",
      "log_date": "2026-01-05",
      "weekday": "星期一",
      "title": "基础垫层浇筑日志",
      "overview": "完成垫层浇筑 120 平方米",
      "status": "draft",
      "weather": "多云",
      "construction_location": "A区一层",
      "construction_team": "土建一班",
      "recorder": "现场记录员"
    }
  ],
  "traceability": "施工日志按关联 WBS 任务匹配，仅作现场记录证据，不代表任务已开工或已完成",
  "detail_rule": "现场执行证据按计划任务的 WBS 任务关联匹配施工日志，仅展示施工日志真实字段；日志数量不作为完成率、实际工程量或开工/完工依据；同一项目内按 wbs_task_id 精确匹配，不混入其他 WBS 任务或其他项目的日志。"
}
```

- `logs` 按 `(log_date, log_no)` 倒序，最新在前。
- `log_count = len(logs)`；**不存在任何由日志数量推导的完成率或工程量字段**。

### 追溯边界文案（`traceability`）

| 情形 | 文案 |
| --- | --- |
| 有匹配日志 | 施工日志按关联 WBS 任务匹配，仅作现场记录证据，不代表任务已开工或已完成 |
| 无匹配日志 | 未找到关联 WBS 任务 {编码} 的施工日志；施工日志仅作现场记录证据，不代表任务已开工或已完成 |
| 任务未关联 WBS | 计划任务未关联 WBS 任务，无法追溯施工日志 |
| 未接入日志查询 | 施工日志查询能力未接入，无法追溯现场执行证据 |

## 三、前后端实际修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 `SiteLogEvidence`、`SiteLogEvidenceLookup`、`ExecutionEvidenceLog`、`ExecutionEvidence` 模型与 `EXECUTION_EVIDENCE_RULE`；`ScheduleRepository` 协议新增 `execution_evidence`；`InMemoryScheduleRepository` 构造新增可选 `site_log_lookup`；`ScheduleService.execution_evidence` 实现（计划锁内取快照，释放后再查日志） |
| `apps/api/app/api/schedule.py` | 新增只读路由 `GET /plans/{plan_id}/tasks/{task_id}/execution-evidence` |
| `apps/api/app/main.py` | 装配计划仓储时注入惰性施工日志证据闭包，映射真实日志字段 |
| `apps/api/tests/test_schedule.py` | 新增 8 项执行证据专项测试与 `_site_log`、`_link_site_log`、`_evidence` 辅助 |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceLog`、`ScheduleExecutionEvidence` 类型与 `getScheduleTaskExecutionEvidence` |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 偏差明细任务列增加“查看现场执行证据”按钮；新增“现场执行证据”卡片（任务/WBS/日志数指标、日志表格、空状态、错误重试、重新查询、关闭）；任务级请求代际令牌防迟到覆盖 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 新增 `executionEvidence` 夹具、mock 方法默认实现与 8 项专项测试 |

未修改 WBS、施工日志、CPM、计划状态机，也未改动已验收的 P1-INTEGRATION-001～031 功能。

## 四、专项与全量测试结果

### 后端专项（`pytest tests/test_schedule.py -k execution_evidence`）：8 passed

| 测试名称 | 覆盖点 |
| --- | --- |
| `test_execution_evidence_with_logs` | 正常查询关联施工日志，字段与 `traceability` 正确 |
| `test_execution_evidence_multiple_logs` | 一个 WBS 任务对应多条日志，按日期倒序 |
| `test_execution_evidence_without_logs` | 无日志返回 `log_count=0`、空列表与明确说明 |
| `test_execution_evidence_wbs_isolation` | 不同 WBS 任务日志严格隔离 |
| `test_execution_evidence_project_isolation` | 其他项目日志不混入；跨项目访问 404 |
| `test_execution_evidence_plan_not_found` | 不存在的计划返回 404 |
| `test_execution_evidence_task_not_found` | 不存在的计划任务返回 404 |
| `test_execution_evidence_read_only` | 查询前后计划任务、施工日志数据不变，事件数不变 |

说明：施工日志查询失败时不返回伪造数据由实现保证——`site_log_lookup` 未注入时返回空列表并给出“未接入”说明，仓储异常会直接向上抛出由 API 层转成错误响应，不会生成占位日志。

### 前端专项（`vitest run tests/components/schedule-workspace.test.tsx`）：35 passed（原 27 + 新增 8）

| 测试名称 | 覆盖点 |
| --- | --- |
| 展示任务关联 WBS 与施工日志 | 正常展示、调用参数正确 |
| 展示多条关联施工日志 | 多条日志 |
| 无施工日志时展示空状态 | 空状态与追溯说明 |
| 加载失败展示错误并可重试 | 错误与重试成功 |
| 项目切换后清空旧任务证据 | 项目切换清空 |
| 计划切换后清空旧任务证据 | 计划切换清空 |
| 任务切换后清空旧任务日志 | 任务切换清空 |
| 迟到响应不覆盖当前任务证据 | 迟到响应隔离 |

### 全量

| 范围 | 结果 |
| --- | --- |
| 后端 `pytest`（排除需本地 PG/Redis 的 4 项环境依赖用例） | **1265 passed / 0 failed / 0 errors**（原 1257 + 新增 8） |
| 前端 `vitest run` | **43 files / 641 tests passed**（原 633 + 新增 8） |

既有测试未删除、未跳过、未降低覆盖。

## 五、静态检查

| 检查 | 结果 |
| --- | --- |
| `ruff check app/main.py app/api/schedule.py app/modules/schedule.py tests/test_schedule.py` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | `✓ Compiled successfully` |

## 六、CI 结果

| 工作流 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51794926493` | `b79085b` | web-check | success（attempt 1） |
| backend-ci | `51794926447` | `b79085b` | api-test | success（attempt 1） |
| backend-ci | `51794926447` | `b79085b` | worker-test | success（attempt 1） |
| backend-ci | `51794926447` | `b79085b` | compose-validate | success（attempt 1） |

## 七、数据追溯边界与无法追溯的情况

1. 追溯链路为“计划任务 → `wbs_task_id` → 施工日志 `wbs_task_ids` 包含该 WBS 任务”。若施工日志未执行 WBS 关联，即使日志内容与现场相关也不会被识别为证据。
2. 施工日志模型的“记录人”取自 `events[0].operator`（创建事件操作人）；日志无事件时 `recorder` 为 `null`，前端显示“—”，不填充默认值。
3. 日志状态（`draft` / `submitted` / `returned` / `archived`）原样返回，未按状态过滤，也未据此判断有效性。
4. 日志数量、日志内容均不作为完成率、实际工程量或开工/完工依据；接口与前端都不做此类换算。
5. 查询全程只读：不修改计划任务实际进度、实际开始日期、实际完成日期，不产生任何写入事件。
6. 若日志数据缺失或被删除（InMemory 重启丢失），追溯结果为空并给出说明，不会补造记录。
7. 前端“查看现场执行证据”仅为展示入口，不构成任何真实权限控制；本任务不涉及认证与 RBAC。

## 八、数据库与治理边界

- 未新增数据库迁移，未执行 Alembic upgrade / downgrade。
- 未新增 ORM 模型、业务表、索引、触发器或 RLS。
- 未连接任何未授权业务数据库；仅使用现有 InMemory Repository 与测试替身。
- 未修改数据库实施授权状态。

## 九、功能提交 SHA

`b79085b77545db289677812f6dbd6c47a600b0b1`
