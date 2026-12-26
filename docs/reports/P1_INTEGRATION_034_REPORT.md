# P1-INTEGRATION-034：施工计划任务与工程试验检测证据联动

- 功能提交：`a5ab34c819172198aafec8981d15228523be87a1`
  `feat(schedule): link testing records as execution evidence (P1-INTEGRATION-034)`
- 复用接口：`GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence`
  （033 既有接口扩展，未新增路由）

## 一、实际关联链路与字段来源

```
施工计划任务 ScheduleTask.wbs_task_id
  → TestingPlan.wbs_task_id（精确等值匹配，仅当前 project_id）
  → Sample.plan_id → TestingPlan.id
  → SubmitOrder.items[].sample_id → Sample.id
  → TestReport.sample_id + TestReport.order_id → 真实取样与委托
```

| 层级 | 关联字段 | 数据来源 | 说明 |
| --- | --- | --- | --- |
| 检测计划 | `TestingPlan.wbs_task_id` | `TestingRepository.list_plans(project_id)` | 只接受显式 WBS 关联；未关联 WBS 的计划不按材料/构件/日期/地点推测归属 |
| 取样记录 | `Sample.plan_id` | `list_samples(project_id)` | 仅通过 plan_id 关联检测计划 |
| 送检委托 | `SubmitOrder.items[].sample_id` | `list_orders(project_id)` | 仅通过委托明细中的 sample_id 关联取样 |
| 检测报告 | `TestReport.sample_id` 且 `TestReport.order_id` | `list_reports(project_id)` | 必须同时匹配样品与真实委托；一个样品多个委托、多个报告全部表达，不取最后一条 |

同一检测计划下的多个取样、多个委托、多个报告全部返回；委托按 `order_no` 排序、报告按 `report_no` 排序，输出稳定可验证。计划按 `plan_no` 排序。报告计数按 `report_id` 去重（报告同时挂在样品与委托下不会重复计数）。

### 快照字段（按真实模型裁剪，未虚构）

- **检测计划**：`plan_id`、`plan_no`、`test_category`、`test_item`、`material_name`、`component`、`location`、`planned_sample_date`、`planned_submit_date`、`status`（`active`/`cancelled`）
- **取样记录**：`sample_id`、`sample_no`、`plan_id`、`sample_date`、`sample_name`、`specification`、`batch_no`、`sample_quantity`（Decimal）、`unit`、`status`（`draft`/`sampled`/`submitted`/`testing`/`reported`/`cancelled`/`returned`）、`site_log_id`
- **送检委托**：`order_id`、`order_no`、`agency_name`、`order_date`、`submit_date`、`expected_report_date`、`status`（`draft`/`submitted`/`testing`/`reported`/`cancelled`/`returned`）、`sample_ids`
- **检测报告**：`report_id`、`report_no`、`sample_id`、`order_id`、`agency_name`、`report_date`、`test_item`、`parameters[]`（`parameter`、`result_value`、`unit`、`standard_desc`、`conclusion`）、`conclusion`（`pass`/`fail`/`undetermined`）、`review_status`（`pending`/`reviewed`）、`remark`

检测参数 `result_value` 全程使用 `Decimal` 序列化为字符串（如 `38.250`、`3.00`），保留原始精度，不转浮点、不参与任何进度计算。

## 二、修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 `TestingEvidenceParameter/Report/Order/Sample/Plan`、`TestingEvidence` 快照模型与 `TestingEvidenceLookup` 查询协议；`ExecutionEvidence` 扩展 `testing_plan_count`/`testing_sample_count`/`testing_order_count`/`testing_report_count`/`testing_plans`/`testing_traceability`；`InMemoryScheduleRepository` 注入 `testing_lookup`；新增 `_testing_evidence()`，在计划锁外调用 |
| `apps/api/app/main.py` | 装配惰性闭包 `_testing_evidence()` 与 `_testing_report_evidence()`，复用 `TestingRepository` 现有 `list_plans/list_samples/list_orders/list_reports` 只读方法 |
| `apps/api/tests/test_schedule.py` | 新增 11 项 034 专项测试与试验检测夹具 |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceTestingParameter/Report/Order/Sample/Plan` 类型，`ScheduleExecutionEvidence` 扩展 6 个字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `TestingEvidenceSection`：按检测计划分组的试验检测分区、结论/审核/计划/取样/委托中文状态标签 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 证据夹具补齐 034 字段；新增 12 项 034 专项测试 |

## 三、数据边界与查询安全

- **只读**：仅调用仓储 `list_*` 与 `get`，不修改检测计划、取样、委托、报告；不产生业务事件。
- **锁安全**：检测证据在计划仓储锁释放后通过惰性闭包查询，避免计划锁与检测仓储锁嵌套。
- **异常不伪装**：查询异常直接向上抛出（专项测试以 `RuntimeError` 断言），不返回伪造空数据，也不伪装成“没有检测记录”。
- **状态区分**：分别说明“查询能力未接入”“计划任务未关联 WBS 任务”“未找到关联 WBS 任务的检测计划”“检测计划暂无取样记录”“取样记录尚未出具检测报告”。
- **真实状态展示**：计划 `cancelled`、取样 `cancelled`/`returned`、委托 `cancelled`/`returned` 均按真实状态展示。
- **明确声明**：检测报告 `pass`/`fail`/`undetermined` 仅为报告原始结论；不等同于项目正式验收结论，不自动转成质量验收合格或质量问题，不自动关闭质量问题，不改变 WBS 或施工计划任务进度，不根据检测计划数量推断工程量或完成率；`review_status` 仅为报告复核状态，不代表第三方资质认证。
- **前端**：报告未审核显示“报告待审核”；无报告不显示任何合格结论；无关联记录显示“关联 WBS 任务暂无工程试验检测记录”；查询失败复用既有错误提示与重试；项目/计划/任务切换与迟到响应沿用 032/033 的请求代际隔离机制；032 施工日志、033 WBS 进度历史分区未改动。

## 四、专项测试结果

### 后端（`pytest tests/test_schedule.py -k "testing or execution_evidence"`）

**33 passed**（033 原有 17 + FIX-01 5 + 034 新增 11）。

| 测试 | 覆盖要求 |
| --- | --- |
| `test_execution_evidence_testing_chain` | 通过 wbs_task_id 查询检测计划；计划→取样→委托→报告精确关联；全部快照字段；Decimal 原值；验收结论声明 |
| `test_execution_evidence_testing_multiple_plans_samples_reports` | 一个 WBS 任务多检测计划；一个计划多取样；一个样品多委托多报告完整表达 |
| `test_execution_evidence_testing_conclusions_and_review_status` | pass/fail/undetermined 原始结论；待审核不被误认为已审核；任务状态不被改变 |
| `test_execution_evidence_testing_cancelled_and_returned` | 计划取消、取样取消、委托取消如实展示 |
| `test_execution_evidence_testing_returned_sample_status` | 取样退回状态如实展示 |
| `test_execution_evidence_testing_requires_explicit_wbs_link` | 未关联 WBS 的检测计划不被推测关联 |
| `test_execution_evidence_testing_wbs_isolation` | 其他 WBS 任务检测记录不混入 |
| `test_execution_evidence_testing_project_isolation` | 不同项目检测记录不混入 |
| `test_execution_evidence_testing_read_only` | 查询前后检测计划、取样、委托、报告、WBS 历史、计划任务、事件均不变 |
| `test_execution_evidence_testing_lookup_failure_not_faked` | 查询异常不返回伪造空数据 |
| `test_execution_evidence_testing_capability_missing` | 查询能力未接入明确区分 |

全部通过真实 `TestClient` 调用执行证据 API 校验最终 JSON 响应。

### 前端（`vitest run tests/components/schedule-workspace.test.tsx`）

**63 passed**（原 51 + 新增 12）。

| 测试 | 覆盖要求 |
| --- | --- |
| 检测计划、取样、委托、报告按链路正常展示 | 检测计划正常展示、关联关系正确 |
| 多个检测计划正确分组 | 多计划分组 |
| 三种检测结论标签与待审核状态正确展示 | 样品全部报告列表、无审核误报 |
| 委托内报告展示三种原始结论标签与待审核状态 | 三种结论标签、待审核、Decimal 参数原值 |
| 一个样品多委托多报告完整展示 | 多报告完整展示 |
| 无报告时不显示检测合格 | 无报告不显示合格 |
| 取消、退回状态按真实状态展示 | 计划取消、取样取消/退回、委托取消 |
| 无关联检测记录时显示空状态 | 空状态 |
| 检测证据查询失败时提供重试 | 错误重试 |
| 项目、计划、任务切换时清空旧检测证据 | 切换清空 |
| 迟到检测证据响应不覆盖当前任务 | 迟到响应隔离 |
| 032 施工日志与 033 进度历史分区无回归 | 032/033 无回归 |

## 五、全量与静态检查结果

| 检查 | 结果 |
| --- | --- |
| 后端全量 `pytest` | **1307 passed, 0 failed, 0 errors**（本次新增后端专项 11 项；033 FIX-01 记录的 1279 为排除环境依赖用例口径，本次全量运行包含全部用例） |
| 前端全量 `vitest run` | **43 files / 669 tests passed**（原 657 + 12） |
| `ruff check .` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | `✓ Compiled successfully` |

033 原有 17 项后端、FIX-01 5 项、032 日志分区用例均无回归；未删除、跳过或弱化任何已有测试。

## 六、CI 运行结果（headSha `a5ab34c`）

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51879545628` | api-test | success（attempt 1） |
| backend-ci | `51879545628` | worker-test | success（attempt 1） |
| backend-ci | `51879545628` | compose-validate | success（attempt 1） |
| frontend-ci | `51879545732` | web-check | success（attempt 1） |

## 七、数据库与授权边界

继续使用现有 InMemory Repository 与既有只读查询架构。未新增数据库迁移、ORM 模型、业务表、索引、触发器或 RLS；未执行 Alembic upgrade / downgrade；未连接任何未经授权的业务数据库；未扩大数据库实施授权范围。未修改 001～033 已关闭任务。

## 八、结论声明

检测报告是**工程试验检测证据**，`pass`/`fail`/`undetermined` 仅为报告原始结论，**不等同于项目正式验收结论**，也不构成自动质量验收、质量问题关闭或进度变更依据。
