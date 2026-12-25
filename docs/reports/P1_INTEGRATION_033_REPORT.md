# P1-INTEGRATION-033 交付报告：施工计划任务与 WBS 进度历史联动

- 任务编号：`P1-INTEGRATION-033`
- 仓库：`https://github.com/bartluo/construction.git`，分支 `main`
- 功能提交：`d4f604c37ecd2e395ada2df8bb951c4abb989e5c`
- 提交信息：`feat(schedule): link WBS progress history as execution evidence (P1-INTEGRATION-033)`
- 性质：在 P1-INTEGRATION-032 执行证据接口上扩展只读历史追溯，未新增重复查询接口

## 一、实际复用的 WBS 历史查询能力

开发前核对了 WBS 模块的真实实现（`apps/api/app/modules/wbs.py`、`apps/api/app/api/wbs.py`）：

| 检查项 | 结论 |
| --- | --- |
| `ProgressRecord` 字段 | `id`、`project_id`、`task_id`、`task_code`、`changed_at`、`before_percent`、`after_percent`、`before_status`、`after_status`、`before_actual_start`、`after_actual_start`、`before_actual_end`、`after_actual_end`、`note`、`site_logs`、`change_records`、`visit_records` |
| `task_id` 语义 | 是 **WBS 任务 ID**，不是施工计划任务 ID；本次联动统一通过计划任务的 `wbs_task_id` 定位 |
| `TaskRepository.history(project_id, task_id)` | 返回该项目该 WBS 任务的进度记录，内部按 `changed_at` 正序；**内部会回调施工日志 / 工程变更 / 现场签证仓储加锁** |
| 证据摘要模型 | `SiteLogEvidenceBrief`、`ChangeEvidenceBrief`、`VisitEvidenceBrief`，字段为日志编号/日期/地点/标题/内容/状态、变更编号/标题/类型/状态、签证编号/事件类型/描述/状态 |
| `/progress/history` 路由 | 支持按项目查询，非本任务必需，未改动 |
| 复用方式 | 计划侧新增可调用协议 `WbsHistoryLookup = Callable[[str, str], list[WbsProgressEvidence]]`，由 `apps/api/app/main.py` 的惰性闭包调用 `app.state.task_repository.history(project_id, task_id)` 并映射为只读快照；**未复制 WBS 历史存储、未新增写入方法** |

锁安全：`history()` 会回调其他仓储的锁，因此计划侧在**释放计划锁之后**才调用该闭包（与 032 的施工日志查询一致），避免计划锁与 WBS / 日志 / 变更 / 签证锁嵌套。

## 二、进度历史字段与证据来源

| 输出字段 | 来源 |
| --- | --- |
| `record_id` | `ProgressRecord.id` |
| `wbs_task_id` / `wbs_task_code` | `ProgressRecord.task_id` / `task_code` |
| `changed_at` | `ProgressRecord.changed_at`（原始时间，前端截取到分钟展示） |
| `before_percent` / `after_percent` | `ProgressRecord.before_percent` / `after_percent`，原值返回 |
| `before_status` / `after_status` | `ProgressRecord.before_status` / `after_status` |
| `before_actual_start` / `after_actual_start` | 同名字段 |
| `before_actual_end` / `after_actual_end` | 同名字段 |
| `note` | `ProgressRecord.note` |
| `site_logs` / `change_records` / `visit_records` | 由 `SiteLogEvidenceBrief` / `ChangeEvidenceBrief` / `VisitEvidenceBrief` 逐字段映射，无编造字段 |

不存在于 WBS 模型的字段（如“记录人”“完成率权重”）一律不输出。

## 三、接口响应结构

复用既有接口，无新增路由：

```
GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence
```

在原响应上新增三个字段，其余字段与 032 保持一致：

```json
{
  "progress_record_count": 2,
  "progress_traceability": "进度填报历史按关联 WBS 任务匹配，仅作填报追溯，不覆盖计划任务实际进度",
  "progress_records": [
    {
      "record_id": "pr-...",
      "wbs_task_id": "wbs-1",
      "wbs_task_code": "3.1",
      "changed_at": "2026-01-06T09:30:00Z",
      "before_percent": 30.0,
      "after_percent": 60.0,
      "before_status": "in_progress",
      "after_status": "completed",
      "before_actual_start": "2026-01-01",
      "after_actual_start": "2026-01-01",
      "before_actual_end": null,
      "after_actual_end": "2026-01-06",
      "note": "二次填报",
      "site_log_ids": [],
      "site_logs": [
        {
          "id": "sl-...",
          "log_no": "LOG-0003",
          "log_date": "2026-01-03",
          "construction_location": "A区二层",
          "title": "结构施工日志",
          "overview": "完成梁板浇筑",
          "status": "draft"
        }
      ],
      "change_record_ids": [],
      "change_records": [
        { "id": "ch-...", "code": "BG-001", "title": "结构变更", "change_type": "technical", "status": "draft" }
      ],
      "visit_record_ids": [],
      "visit_records": [
        { "id": "vs-...", "code": "QZ-001", "event_type": "site_condition", "event_description": "现场签证事件", "status": "draft" }
      ]
    }
  ]
}
```

- `progress_records` 按 `changed_at` **倒序**。
- 只包含 `item.project_id == project_id` 且 `item.task_id == task.wbs_task_id` 的记录。
- 三级归属校验不变：项目存在 → 计划属于该项目 → 任务属于该计划，否则 404。

### `progress_traceability` 文案

| 情形 | 文案 |
| --- | --- |
| 有历史 | 进度填报历史按关联 WBS 任务匹配，仅作填报追溯，不覆盖计划任务实际进度 |
| 无历史 | 关联 WBS 任务 {编码} 暂无进度填报历史；进度历史仅作填报追溯，不代表计划任务的实际进度 |
| 未关联 WBS | 计划任务未关联 WBS 任务，无法追溯进度填报历史 |
| 未接入历史查询 | WBS 进度历史查询能力未接入，无法追溯进度填报历史 |

查询异常不捕获：由闭包直接向上抛出，API 层返回错误响应，**不会返回空历史伪装成“无历史”，也不会伪造记录**。

## 四、前后端修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 `ExecutionEvidenceBriefLog`、`ExecutionEvidenceBriefChange`、`ExecutionEvidenceBriefVisit`、`ExecutionEvidenceProgress`、`WbsProgressEvidence` 模型与 `WbsHistoryLookup` 协议；`ExecutionEvidence` 增加 `progress_record_count`、`progress_records`、`progress_traceability`；仓储构造新增可选 `wbs_history_lookup`；新增 `_progress_evidence`（计划锁外调用、倒序、项目与 WBS 双过滤） |
| `apps/api/app/main.py` | 装配计划仓储时注入惰性 `_wbs_progress_evidence` 闭包，复用 `task_repository.history()` 并逐字段映射 |
| `apps/api/tests/test_schedule.py` | 新增 9 项进度历史专项测试与 `_progress`、`_change_record`、`_visit_record` 辅助 |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceBriefLog`、`ScheduleExecutionEvidenceBriefChange`、`ScheduleExecutionEvidenceBriefVisit`、`ScheduleExecutionEvidenceProgress` 类型；`ScheduleExecutionEvidence` 增加进度历史字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 证据卡片新增“WBS 进度填报历史”分区（时间、前后完成率、前后状态、实际日期变化、填报说明、关联证据列）；施工日志单独分区；`PROGRESS_LIMIT = 20` 展示上限与“显示更多”；空状态、错误重试复用现有机制；切换项目/计划/任务时重置上限与结果 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 新增 `progressRecord` 夹具、证据夹具补充进度字段与 11 项进度历史专项测试 |

未修改 WBS 模块、施工日志、工程变更、现场签证、CPM、计划状态机，也未改动 P1-INTEGRATION-001～032 的业务规则。

## 五、专项与全量测试结果

### 后端专项（`pytest tests/test_schedule.py -k execution_evidence`）：17 passed（032 的 8 项 + 033 新增 9 项）

| 新增测试名称 | 覆盖点 |
| --- | --- |
| `test_execution_evidence_progress_history` | 一个 WBS 多条历史、倒序、前后完成率、前后状态、实际开始/完成日期变化、填报说明 |
| `test_execution_evidence_progress_evidence_links` | 历史关联的施工日志、工程变更、现场签证证据字段 |
| `test_execution_evidence_progress_empty` | 无历史返回空列表与明确说明 |
| `test_execution_evidence_progress_wbs_isolation` | 不同 WBS 任务历史严格隔离 |
| `test_execution_evidence_progress_project_isolation` | 其他项目历史不混入；跨项目 404 |
| `test_execution_evidence_progress_plan_not_found` | 不存在的计划 404 |
| `test_execution_evidence_progress_task_not_found` | 不存在的计划任务 404 |
| `test_execution_evidence_progress_read_only` | 查询前后 WBS 任务、进度历史、计划任务、事件均不变，计划任务实际完成率仍为 0 |
| `test_execution_evidence_progress_lookup_failure_not_faked` | WBS 历史查询异常向上抛出，不返回伪造数据 |

### 前端专项（`vitest run tests/components/schedule-workspace.test.tsx`）：46 passed（032 的 35 项 + 033 新增 11 项）

| 新增测试名称 | 覆盖点 |
| --- | --- |
| 展示进度填报历史与调整前后完成率 | 正常展示与前后百分比 |
| 多条历史按时间倒序展示 | 倒序 |
| 展示调整前后状态与实际日期变化 | 前后状态、日期变化 |
| 展示历史关联的施工日志、工程变更与现场签证证据 | 关联证据 |
| 无历史时展示空状态 | 空状态 |
| 进度历史加载失败可重试 | 错误与重试 |
| 项目切换后清空旧进度历史 | 项目切换清空 |
| 计划切换后清空旧进度历史 | 计划切换清空 |
| 任务切换后清空旧进度历史 | 任务切换清空 |
| 迟到响应不覆盖当前任务的进度历史 | 迟到响应隔离 |
| 大量历史按展示上限分页并可展开 | 展示上限与展开 |

### 全量

| 范围 | 结果 |
| --- | --- |
| 后端 `pytest`（排除需本地 PG/Redis 的 4 项环境依赖用例） | **1274 passed / 0 failed / 0 errors**（原 1265 + 新增 9） |
| 前端 `vitest run` | **43 files / 652 tests passed**（原 641 + 新增 11） |

既有测试未删除、未跳过、未降低覆盖；032 的施工日志执行证据 8 项后端测试与 8 项前端测试全部保持通过（无回归）。

## 六、静态检查

| 检查 | 结果 |
| --- | --- |
| `ruff check app/main.py app/modules/schedule.py tests/test_schedule.py` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | `✓ Compiled successfully` |

## 七、CI 结果

| 工作流 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51802092632` | `d4f604c` | web-check | success（attempt 1） |
| backend-ci | `51802092617` | `d4f604c` | api-test | success（attempt 1） |
| backend-ci | `51802092617` | `d4f604c` | worker-test | success（attempt 1） |
| backend-ci | `51802092617` | `d4f604c` | compose-validate | success（attempt 1） |

## 八、数据追溯边界

1. 追溯链路为“施工计划任务 → `wbs_task_id` → WBS 任务进度历史 → 本次填报关联证据”。WBS 任务 ID 与计划任务 ID 是两套标识，接口全程使用 `wbs_task_id`，不使用计划任务 ID 查询 WBS 历史。
2. 进度历史原样展示，**不覆盖** `ScheduleTask` 的实际进度、实际开始日期或实际完成日期；专项测试断言计划任务实际完成率仍为原始值。
3. 历史记录数量、调整后完成率均不转换为计划任务的完成率、工程量或进度权重，接口与前端都不做此类换算。
4. 记录人、权重等 WBS 模型中不存在的字段不输出；关联证据仅输出 brief 模型真实具备的字段。
5. 若日志、变更、签证被后续删除，历史记录仍保留（WBS 侧行为），其关联摘要以查询时结果为准。
6. 查询全程只读：不修改 WBS 历史、施工计划任务、施工日志、工程变更、现场签证数据，不产生任何事件。
7. 前端展示上限为 20 条并提供“显示更多”，避免一次性无限渲染；不做前端进度计算。

## 九、数据库与治理边界

- 未新增数据库迁移，未执行 Alembic upgrade / downgrade。
- 未新增 ORM 模型、业务表、索引、触发器或 RLS。
- 未连接任何未授权业务数据库；仅使用现有 InMemory Repository 与测试替身。
- 未修改数据库实施授权状态；未修改 WBS 历史记录与施工计划任务实际进度。
- 未引入新的审批流程、身份授权或 RBAC 声明。

## 十、功能提交 SHA

`d4f604c37ecd2e395ada2df8bb951c4abb989e5c`

---

## 附：P1-INTEGRATION-033-FIX-01 修复记录

- 修复提交：`c29f266f295f39eae8526929c7d3fdfe9e25201b`
- 提交信息：`fix(schedule): preserve WBS progress evidence source IDs (P1-INTEGRATION-033-FIX-01)`
- 范围：仅修复原始证据关联 ID 的传递与展示；未改 WBS 进度填报规则、施工日志/工程变更/现场签证业务逻辑、施工计划任务实际进度；未新增路由。

### 一、问题原因

WBS `ProgressRecord` 保存了 `site_log_ids`、`change_record_ids`、`visit_record_ids` 三个原始关联 ID 数组，但 033 引入的跨模块只读快照 `WbsProgressEvidence` 只声明了 brief 列表，未声明这三个 ID 字段；`main.py` 的 `_wbs_progress_evidence()` 映射与 `schedule.py` 的 `_progress_evidence()` 映射同样未传递，导致最终 `execution-evidence` 接口返回的 `site_log_ids` / `change_record_ids` / `visit_record_ids` 恒为空数组。

后果：一旦关联业务记录被删除或不可查询，brief 为空，前端无法区分“从未关联证据”和“曾经关联但当前不可查询”。

### 二、修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | `WbsProgressEvidence` 新增 `site_log_ids`、`change_record_ids`、`visit_record_ids`；`_progress_evidence()` 映射补齐三字段 |
| `apps/api/app/main.py` | `_wbs_progress_evidence()` 逐项映射 WBS `ProgressRecord` 的三个原始 ID 数组 |
| `apps/api/tests/test_schedule.py` | 新增 5 项 FIX-01 专项测试与 `_linked_progress` 辅助 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | `evidenceLinks()` 改为以原始 ID 为准：brief 存在展示“编号(ID)”，brief 缺失展示“ID（关联记录当前不可查询）”；三类证据分别分组；无 ID 显示“无关联证据” |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 原“历史关联证据”用例补齐原始 ID；新增 5 项 FIX-01 专项测试 |

### 三、原始关联 ID 的传递路径

```
WBS ProgressRecord.site_log_ids / change_record_ids / visit_record_ids
  → main.py _wbs_progress_evidence() 逐项赋值（保留原值与原顺序）
  → schedule.py WbsProgressEvidence（新增三字段）
  → schedule.py _progress_evidence() 直接透传 item.xxx_ids
  → ExecutionEvidenceProgress.site_log_ids / change_record_ids / visit_record_ids
  → GET .../tasks/{task_id}/execution-evidence JSON
  → 前端 evidenceLinks() 以 ID 为主键匹配 brief
```

原始 ID 不与 brief 互推：brief 由 WBS `history()` 按原始 ID 重建或使用固化快照，ID 始终以 `ProgressRecord` 为准，不因关联记录删除而丢失。

### 四、删除关联业务记录后的验证结果

`test_execution_evidence_progress_source_ids_survive_deletion` 通过真实 TestClient 验证：

1. 建立含三类证据关联的进度填报，再 `DELETE /api/v1/projects/{project_id}/changes/{change_id}` 删除工程变更。
2. 调用执行证据接口，返回记录的 `site_log_ids`、`change_record_ids`、`visit_record_ids` 与删除前完全一致（保留原始值与顺序）。
3. 施工日志、现场签证的 brief 仍按原始 ID 正确对应。

说明：WBS 侧 `history()` 在写入时已固化 brief 快照（`ProgressRecord.site_logs` 等），删除关联单据后快照仍保留，属 WBS 既有行为，本次未改动；本次修复保证的是 ID 不丢，前端在 brief 确实为空时展示“关联记录当前不可查询”。

### 五、新增测试

后端（`pytest tests/test_schedule.py -k execution_evidence`：22 passed，原 17 + 新增 5）：

| 测试名称 | 覆盖点 |
| --- | --- |
| `test_execution_evidence_progress_source_ids` | 三类原始 ID 完整传递、顺序不变、ID 与 brief 一一对应 |
| `test_execution_evidence_progress_source_ids_survive_deletion` | 关联业务记录删除后原始 ID 仍保留 |
| `test_execution_evidence_progress_ids_wbs_isolation` | 不同 WBS 任务历史 ID 不串入 |
| `test_execution_evidence_progress_ids_project_isolation` | 不同项目历史 ID 不串入 |
| `test_execution_evidence_progress_ids_read_only` | 查询只读，WBS 历史、计划任务、事件不变 |

前端（`vitest run tests/components/schedule-workspace.test.tsx`：51 passed，原 46 + 新增 5）：

| 测试名称 | 覆盖点 |
| --- | --- |
| brief 存在时展示编号与原始 ID | 正常 brief 展示 |
| brief 缺失但原始 ID 存在时展示不可查询状态并保留 ID | 不可查询状态 |
| 三类证据 ID 分组展示互不混淆 | 分组正确 |
| 无原始 ID 且无 brief 时显示无关联证据 | 无关联证据 |
| 项目、计划、任务切换时不残留旧证据 ID | 切换清空 |

### 六、全量测试与静态检查

| 检查 | 结果 |
| --- | --- |
| 后端全量 `pytest`（排除需本地 PG/Redis 的 4 项环境依赖用例） | **1279 passed / 0 failed / 0 errors**（原 1274 + 新增 5） |
| 前端 `vitest run` | **43 files / 657 tests passed**（原 652 + 新增 5） |
| `ruff check app/main.py app/modules/schedule.py tests/test_schedule.py` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` / `tsc --noEmit` / `next build` | 退出码 0 / 退出码 0 / `✓ Compiled successfully` |

033 原有 17 项后端、46 项前端专项测试无回归；排序、展示上限、重试与请求代际隔离机制均未改动。

### 七、CI 运行结果

| 工作流 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51808559479` | `c29f266` | web-check | success（attempt 1） |
| backend-ci | `51808559523` | `c29f266` | api-test | success（attempt 1） |
| backend-ci | `51808559523` | `c29f266` | worker-test | success（attempt 1） |
| backend-ci | `51808559523` | `c29f266` | compose-validate | success（attempt 1） |

### 八、边界确认

未修改 WBS 进度填报规则、施工日志/工程变更/现场签证业务逻辑、施工计划任务实际进度；未新增路由、数据库迁移、ORM、表、索引、触发器或 RLS；未执行 Alembic upgrade / downgrade；仍为 InMemory Repository 只读查询架构。
