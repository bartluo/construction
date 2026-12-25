# P1-INTEGRATION-031 交付报告：施工计划执行偏差分析与预警

- 任务编号：`P1-INTEGRATION-031`
- 仓库：`https://github.com/bartluo/construction.git`
- 分支：`main`
- 功能提交：`7a1a6e3025d77a5a406dd0eeb9c87d8b1b2c389d`
- 提交信息：`feat(schedule): add plan execution variance analysis (P1-INTEGRATION-031)`
- 性质：进度管理业务增强，只读分析能力；未重做 WBS、施工计划或 CPM

## 一、开发前检查结论

检查了 `apps/api/app/modules/schedule.py`、`apps/api/app/api/schedule.py`、`apps/web/src/app/(app)/schedule/`、`apps/web/src/lib/api-client.ts` 与既有施工计划测试，结论如下。

| 检查项 | 现状 | 处理方式 |
| --- | --- | --- |
| 计划日期 / 实际日期 | `ScheduleTask` 已有 `start_date`、`end_date`、`actual_start`、`actual_end` | 直接复用 |
| 计划完成率 / 实际完成率 | 已有 `planned_percent`、`actual_percent`，服务层已有 `_planned_percent(task, as_of)` 按时点线性折算 | 复用 `_planned_percent`，不在前端重算 |
| 关键线路标识 | CPM 结果 `CpmResult.tasks[].is_critical` | 复用当前版本 CPM 结果，不重算 CPM |
| 计划状态 | `SchedulePlan.status`（draft / pending_review / approved / published / archived） | 复用，未发布计划不做偏差判定 |
| 既有 `variance` 能力 | 仅返回总体进度偏差、里程碑偏差与逾期窗口，无偏差类型分类、无滞后天数、无去重汇总 | 保留不动，新增只读 `execution-deviation` 能力，不另建重复计算体系 |

`variance` 与 `warnings` 接口保持不变，本任务只新增只读分析入口。

## 二、API 路径与响应结构

### 2.1 路径

```
GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/execution-deviation?as_of=YYYY-MM-DD
```

- `as_of` 可选；缺省取服务端当前 UTC 日期作为分析基准日期。
- 只读 GET，无任何写入接口。
- 计划不存在或跨项目访问返回 `404`，复用既有 `_ensure_project` 与 `_require_plan` 校验。
- OpenAPI 由 FastAPI 自动生成，无需手工维护快照。

### 2.2 响应结构

```json
{
  "data": {
    "project_id": "p1",
    "plan_id": "plan-1",
    "plan_code": "PLAN-1",
    "plan_name": "主体施工计划",
    "plan_status": "published",
    "as_of": "2026-01-11",
    "applicable": true,
    "not_applicable_reason": null,
    "summary": {
      "task_count": 12,
      "not_started_task_count": 3,
      "normal_task_count": 6,
      "lagged_task_count": 4,
      "overdue_unfinished_task_count": 2,
      "late_completion_task_count": 1,
      "critical_delay_task_count": 2,
      "data_insufficient_task_count": 1,
      "start_delay_task_count": 1,
      "progress_behind_task_count": 2,
      "planned_percent": 62.5,
      "actual_percent": 48.33,
      "progress_variance": -14.17,
      "as_of": "2026-01-11",
      "detail_rule": "…"
    },
    "deviation_counts": {
      "start_delay": 1,
      "overdue_unfinished": 2,
      "progress_behind": 2,
      "late_completion": 1,
      "critical_delay": 2
    },
    "tasks": [
      {
        "plan_id": "plan-1",
        "task_id": "task-1",
        "wbs_task_id": "wbs-1",
        "wbs_task_code": "3.1",
        "wbs_task_name": "主体结构",
        "code": "T-01",
        "name": "基础开挖",
        "planned_start_date": "2026-01-01",
        "planned_end_date": "2026-01-05",
        "actual_start_date": "2026-01-02",
        "actual_end_date": null,
        "planned_percent": 100,
        "actual_percent": 40,
        "progress_variance": -60,
        "status": "in_progress",
        "is_critical": true,
        "is_lagged": true,
        "is_critical_delay": true,
        "deviation_types": ["overdue_unfinished", "progress_behind", "critical_delay"],
        "max_lag_days": 6,
        "lag_days_by_type": {"overdue_unfinished": 6, "progress_behind": 0, "critical_delay": 6},
        "is_data_insufficient": false,
        "data_insufficient_reasons": [],
        "basis": ["未完成，基准日期 2026-01-11 晚于计划完成日期 2026-01-05", "关键线路任务存在滞后事实"]
      }
    ],
    "detail_rule": "…"
  }
}
```

### 2.3 汇总口径

- 所有汇总值由后端基于真实任务数据计算，前端不重算任何进度指标。
- `lagged_task_count` 按任务去重：同一任务多个偏差只计一次。
- `planned_percent` / `actual_percent` 为任务级完成率的算术平均，保留 2 位小数；无任务时为 `0.0`。
- `progress_variance = actual_percent - planned_percent`，可为负值，前端按原值展示，不取绝对值。
- `normal_task_count` 为既无滞后事实、也无数据不足原因的任务数。
- `deviation_counts` 按偏差类型统计任务数，同样按任务去重。

## 三、偏差判定规则

判定时点为 `as_of`，只使用任务计划日期、实际日期与完成率。

| 偏差类型 | 代码 | 判定条件 | 滞后天数口径 |
| --- | --- | --- | --- |
| 开始滞后 | `start_delay` | 任务未开始且 `as_of > planned_start_date` | `as_of - planned_start_date` 自然日 |
| 逾期未完成 | `overdue_unfinished` | 任务未完成且 `as_of > planned_end_date` | `as_of - planned_end_date` 自然日 |
| 进度落后 | `progress_behind` | `actual_percent < planned_percent(as_of)` 且计划完成率 > 0 | 记 0（该事实不含天数） |
| 逾期完成 | `late_completion` | 已完成且 `actual_end > planned_end_date` | `actual_end - planned_end_date` 自然日 |
| 关键线路滞后 | `critical_delay` | 关键线路任务已存在上述任一滞后事实 | 取该任务其他偏差天数的最大值 |

补充约束：

- 正常施工中的任务不会仅因实际完成率低于 100% 被判定为滞后：计划完成率按计划工期线性折算，与实际进度同口径比较。
- 基准日期早于计划开始日期时计划完成率为 0，不做“进度落后”判定。
- 缺失计划完成率或实际完成率不会被伪造为 0；缺失必要日期时在 `data_insufficient_reasons` 中给出明确原因（如“缺少实际完成日期，无法判定逾期完成”“缺少实际开始日期，无法确认开始偏差”）。
- 滞后天数为自然日差值，负数不显示为正数：只有真正晚于计划日期才会产生天数。
- 同一任务可同时存在多个偏差事实，`deviation_types` 按固定顺序全部返回；汇总任务数按任务去重。
- 计划状态不属于 `published` / `in_progress` / `active` 时，`applicable=false` 并返回 `not_applicable_reason`，不产出任何偏差判定。
- 分析全程只读：不修改原始计划、任务、进度记录或 CPM 结果，不产生事件日志。

## 四、前端实现

在施工计划工作台新增第 13 个分区“执行偏差分析”，复用既有 `SectionCard`、`Metric`、`TextTable`、`Empty`、`ErrorText` 等共享组件，保持现有视觉风格。

| 能力 | 实现 |
| --- | --- |
| 计划选择与项目切换 | 复用工作台顶部“选择计划项目”“选择施工计划”，分区内显示当前计划编码与名称 |
| 总体指标卡片 | 12 张卡片：任务总数、未开始、正常执行、计划滞后、逾期未完成、逾期完成、关键线路滞后、数据不足、计划完成率、实际完成率、进度差值、分析基准日期 |
| 偏差类型统计 | 5 类偏差数量卡片 |
| 任务偏差明细表 | 任务、状态、计划起止、实际起止、计划%、实际%、进度差值、偏差类型、滞后天数、关键线路、判定依据、数据不足 |
| 按偏差类型筛选 | 下拉框，取值来自后端 `deviation_types` |
| 按关键线路筛选 | “全部任务 / 仅关键线路滞后” |
| 搜索 | 任务名称或任务编码 |
| 滞后天数与判定依据 | 直接展示后端 `max_lag_days` 与 `basis`，不在前端重算 |
| 加载 / 空 / 错误 / 重试 | 加载中提示、无计划与无结果空状态、错误文本 + “重试执行偏差分析”按钮 |
| 迟到响应隔离 | 请求发起时记录项目与计划，响应返回后校验仍为当前项目与计划，否则丢弃；项目或计划切换时重置筛选条件与结果 |

关键线路滞后同时以文字“关键线路滞后”呈现，并保留偏差类型列中的文字说明，不只依赖颜色区分。

未新增“自动纠偏”“智能预测”等无数据依据的功能。

## 五、文件变更清单

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 `ExecutionDeviationTask`、`ExecutionDeviationSummary`、`ExecutionDeviation` 模型；`ScheduleRepository` 协议新增 `execution_deviation`；实现只读分析方法与 `_execution_deviation_row`、`_execution_deviation_summary` 纯函数；新增 `APPLICABLE_PLAN_STATUS`、`EXECUTION_DEVIATION_RULE`、状态常量 |
| `apps/api/app/api/schedule.py` | 新增只读路由 `GET /plans/{plan_id}/execution-deviation` |
| `apps/api/tests/test_schedule.py` | 新增 11 项执行偏差专项测试与 `_deviation`、`_deviation_row`、`_publish_plan` 辅助函数 |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionDeviationTask`、`ScheduleExecutionDeviationSummary`、`ScheduleExecutionDeviation` 类型与 `getScheduleExecutionDeviation` 方法 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `ExecutionDeviationSection` 分区组件 |
| `apps/web/src/app/(app)/schedule/types.ts` | 分区列表新增“执行偏差分析” |
| `apps/web/src/app/(app)/schedule/schedule-workspace.tsx` | 注册新分区渲染分支 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 新增 8 项执行偏差专项测试与夹具，分区数量断言由 12 更新为 13 |

未修改后端其他模块、数据库、ORM、Alembic、RLS、治理状态，也未改动既有 `variance`、`warnings`、CPM 与计划状态机逻辑。

## 六、测试结果

### 6.1 后端专项测试

`pytest tests/test_schedule.py -k execution_deviation` → **11 passed**

| 用例 | 覆盖点 |
| --- | --- |
| `test_execution_deviation_normal_tasks` | 正常开始、正常完成任务无偏差 |
| `test_execution_deviation_start_delay` | 超过计划开始日期但未开始 |
| `test_execution_deviation_boundary_day_not_overdue` | 边界日期当天不误判逾期（基准日 = 计划开始/完成日） |
| `test_execution_deviation_progress_behind_not_judged_by_100` | 进度低于计划才判滞后，未按 100% 一刀切 |
| `test_execution_deviation_late_completion` | 已完成但实际完成日期晚于计划 |
| `test_execution_deviation_critical_path_delay` | 关键线路滞后识别 |
| `test_execution_deviation_multiple_facts_dedup_summary` | 多偏差同时存在时汇总去重 |
| `test_execution_deviation_missing_data_reported` | 缺失日期数据不足原因 |
| `test_execution_deviation_plan_status_not_applicable` | 计划状态不适用时返回原因且不产出偏差 |
| `test_execution_deviation_project_isolation` | 跨项目计划 404、其他项目不混入 |
| `test_execution_deviation_read_only` | 只读接口不改变任务数据与事件 |

### 6.2 前端专项测试

`vitest run tests/components/schedule-workspace.test.tsx` → **27 passed**（含新增 8 项）

| 用例 | 覆盖点 |
| --- | --- |
| 汇总指标、偏差统计与明细由后端结果展示 | 指标卡片、统计区、明细行、判定依据、数据不足原因 |
| 按偏差类型筛选任务 | 偏差类型下拉 |
| 按关键线路筛选任务 | 关键线路筛选 |
| 按任务名称或编码搜索 | 搜索与无结果空状态 |
| 加载失败时显示错误并可重试 | 错误展示与重试成功 |
| 计划状态不适用时展示原因而不是偏差数据 | `applicable=false` 处理 |
| 项目切换后清空旧结果且迟到响应不覆盖新项目 | 项目切换清空 + 迟到响应隔离 |
| 计划切换后清空旧结果且迟到响应不覆盖新计划 | 计划切换清空 + 迟到响应隔离 |

### 6.3 全量测试

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| 后端全量 | `pytest --ignore=tests/test_b1_database.py` 并 deselect 3 项真实依赖用例 | **1249 tests, 0 failures, 0 errors, 0 skipped**（junitxml 统计） |
| 前端全量 | `vitest run` | **43 files / 633 tests passed** |

真实依赖用例（`test_b1_database.py`、`test_readiness_checks_real_dependencies`、`test_real_postgresql_select_one`、`test_real_redis_ping_and_roundtrip`）需要本地 PostgreSQL / Redis 实例，本机未启动，属环境依赖，与本次改动无关；未删除或跳过任何既有用例。

## 七、静态检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `ruff check app/api/schedule.py app/modules/schedule.py tests/test_schedule.py` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 72 source files |
| ESLint | `eslint .` | 退出码 0，无输出 |
| TypeScript | `tsc --noEmit` | 退出码 0 |
| Next.js build | `next build` | `✓ Compiled successfully` |

说明：`ruff format --check .` 在全仓库存在大量与本任务无关的历史未格式化文件（如 `app/api/change.py`、`app/api/document.py`），为保持改动范围最小，未对既有文件做整文件格式化；本任务新增代码已满足 `ruff check` 的行长与规范要求。

## 八、CI 结果

推送 `main` 后的 GitHub Actions 实际运行：

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51785941269` | `7a1a6e3` | web-check | success（attempt 1） |
| backend-ci | `51785941406` | `7a1a6e3` | compose-validate | success（attempt 1） |
| backend-ci | `51785941406` | `7a1a6e3` | worker-test | success（attempt 1） |
| backend-ci | `51785941406` | `7a1a6e3` | api-test | success（attempt 1） |

## 九、数据库与治理边界

- 未新增任何 Alembic migration，未执行 upgrade / downgrade 或任何数据库写操作。
- 未新增真实数据库表、索引、触发器或 RLS 策略。
- 未把 InMemory Repository 改成 SQLAlchemy Repository；本任务只使用现有 InMemory Repository、服务层与测试替身。
- 未改变现有计划审批、发布、归档状态机；未增加任何写入接口。
- 当前数据库实施授权仍未开放；代码功能完成不代表数据库或生产环境已获授权。

## 十、未覆盖事项与真实边界

1. 分析基准日期缺省为服务端当前日期；如需指定历史时点，前端当前未提供日期选择控件，仅支持 API 传入 `as_of`。
2. 关键线路标识依赖当前版本 CPM 计算结果；若尚未执行 CPM 计算，则所有任务 `is_critical=false`，不会误报关键线路滞后。
3. 计划完成率采用服务层既有的按时点线性折算口径（`_planned_percent`），未引入加权、挣值或其他更复杂模型。
4. `progress_behind` 的滞后天数记为 0，其严重程度通过 `progress_variance` 体现；`max_lag_days` 取该任务各偏差天数的最大值。
5. 汇总完成率为任务级算术平均，不是按工程量或金额加权的完成率。
6. 偏差分析为只读快照，不落库、不做趋势对比、不做预警推送；本任务范围内不包含“自动纠偏”“智能预测”等能力。
7. 真实 PostgreSQL / Redis 依赖用例未在本地执行，其通过情况以 CI `backend-ci` 的 api-test Job 结果为准（本次 success）。

## 附：P1-INTEGRATION-031-FIX-01 修复记录

- 修复提交：`9d60a680d768aba091be184f14a54dcd98bcd3a1`
- 提交信息：`fix(schedule): correct execution deviation edge cases (P1-INTEGRATION-031-FIX-01)`
- 范围：仅后端 3 个文件；前端无改动，未新增前端测试；未重做 031，未修改无关模块。

### 一、问题 1：受阻任务开始状态误判

原实现 `is_started = is_done or task.status in STATUS_RUNNING` 遗漏了 `actual_start`，且把 `blocked` 一律当成未开始，导致“受阻但已实际开工”的任务被误报 `start_delay`。

修复方式（`apps/api/app/modules/schedule.py` 的 `_execution_deviation_row`）：

1. 新增 `has_actual_start = task.actual_start is not None`，有实际开始日期即视为已开始。
2. `start_delay` 仅在“状态明确为 `not_started` 且无 `actual_start` 且基准日期晚于计划开始日期”时产生。
3. `blocked` 且无 `actual_start` 时不再判定未开始，改为披露数据不足原因“任务状态为受阻且缺少实际开始日期，无法确认是否已开始”。
4. 逾期未完成、进度落后、逾期完成、关键线路滞后与汇总去重规则均未改动；计划状态机未改动。

### 二、问题 2：`as_of` 日期参数校验

原实现以字符串接收 `as_of` 后在函数体内 `date.fromisoformat()`，非法输入会抛异常导致 HTTP 500。

修复方式（`apps/api/app/api/schedule.py`）：

```python
as_of: Annotated[date | None, Query(description="分析基准日期，缺省为当前 UTC 日期")] = None
```

- 由 FastAPI 在路由入口完成日期格式与存在性校验，非法格式或不存在日期返回 422。
- 不传 `as_of` 时仍为 `None`，服务层沿用当前 UTC 日期。
- 既有 `variance` 路由未改动。

### 三、新增测试

`apps/api/tests/test_schedule.py` 新增 8 项，`-k execution_deviation` 专项由 11 项增至 19 项：

| 测试名称 | 覆盖点 |
| --- | --- |
| `test_execution_deviation_blocked_with_actual_start` | blocked + actual_start 有值：无 `start_delay` |
| `test_execution_deviation_blocked_without_actual_start` | blocked + actual_start 为空：无 `start_delay`，报告数据不足原因 |
| `test_execution_deviation_not_started_without_actual_start` | not_started + 无实际开始 + 已过计划开始：正确识别 `start_delay` |
| `test_execution_deviation_in_progress_with_actual_start` | in_progress + actual_start 有值：保持原判定 |
| `test_execution_deviation_as_of_valid` | 合法 `as_of` 正常分析并回显 |
| `test_execution_deviation_as_of_invalid_format` | 非法格式 `not-a-date` 返回 422 |
| `test_execution_deviation_as_of_nonexistent_date` | `2026-02-30` 返回 422 |
| `test_execution_deviation_as_of_omitted` | 不传 `as_of` 仍正常工作 |

说明：单任务计划的 CPM 会把该任务判为关键线路，故 blocked 用例只断言“无 `start_delay` 且报告数据不足”，不对关键线路标记作额外断言。

### 四、测试与静态检查结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 专项 | `pytest tests/test_schedule.py -k execution_deviation` | 19 passed |
| 本文件全量 | `pytest tests/test_schedule.py` | 通过（退出码 0） |
| 后端全量 | `pytest`（排除需本地 PG/Redis 的 4 项环境依赖用例） | **1257 passed, 0 failures, 0 errors** |
| Ruff | `ruff check app/api/schedule.py app/modules/schedule.py tests/test_schedule.py` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 72 source files |

既有测试未删除、未跳过、未降低覆盖；后端全量用例数由 1249 增至 1257，与新增 8 项一致。

### 五、CI 结果

| 工作流 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | `51788532084` | `9d60a68` | api-test / worker-test / compose-validate | success（attempt 1） |
| frontend-ci | 未触发 | `9d60a68` | — | 本次仅改动后端文件，未命中前端路径过滤 |

### 六、治理边界

未新增数据库迁移，未执行 upgrade / downgrade，未新增 ORM、表、索引、触发器或 RLS，未修改数据库治理授权状态；仍只使用 InMemory Repository 与现有测试替身。

### 七、遗留边界

1. `blocked` 且缺少 `actual_start` 的任务，开始状态本身无法确认，因此既不判开始滞后，也不进入“正常执行”计数，而是计入数据不足，需由现场补录实际开始日期后才能得到确定结论。
2. `blocked` 任务若已超过计划完成日期，仍按“未完成”规则判定逾期未完成，该行为在 FIX-01 中保持不变。
3. 前端未增加 `as_of` 日期选择控件，非法日期仅在直接调用 API 时才会出现，因此本次未新增前端测试。
