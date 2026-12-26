# P1-INTEGRATION-037：施工计划任务与劳务实际投入证据联动

- 功能提交：`5ad10446036c8196efed5cb3d1b3c7be5d0481e3`
  `feat(schedule): link labor usage as execution evidence (P1-INTEGRATION-037)`
- 复用接口：`GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence`
  （033～036 既有接口扩展，未新增路由）

## 一、实际修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/site_log.py` | 人员投入记录增加可选 `wbs_task_id`：`LaborInput`（输入模型）与 `LaborRecord`（存储模型）各 1 字段；`set_labor_records` 在劳务组织解析之后、写入锁之外对每条记录执行既有 `_check_wbs(project_id, wbs_task_id)` |
| `apps/api/app/modules/schedule.py` | 新增 `LaborEvidenceCompany`、`LaborEvidenceTeam`、`LaborEvidenceRecord`、`LaborEvidence` 快照模型与 `LaborEvidenceLookup` 查询协议；`ExecutionEvidence` 扩展 17 个劳务证据字段；`InMemoryScheduleRepository.__init__` 注入 `labor_lookup`；新增 `_labor_evidence()`，在计划锁之外调用 |
| `apps/api/app/main.py` | 装配惰性闭包 `_labor_evidence()`：按 `site_log_repository.list_raw_logs(project_id)` 中人员投入记录的显式 `wbs_task_id` 精确匹配，劳务公司与班组经 `labor_repository.get_company/get_team` 只读查询 |
| `apps/api/tests/test_schedule.py` | 新增 16 项 037 专项测试（含真实 `TestClient` 校验最终 JSON） |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceLaborCompany/Team/Record` 类型；`ScheduleExecutionEvidence` 扩展 17 字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `LaborEvidenceSection` 分区：汇总指标、按施工日志分组的劳务投入记录、劳务公司与班组档案状态提示 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 证据夹具补齐 037 默认字段；新增 14 项 037 专项测试 |

未修改：劳务公司/班组/人员档案、考勤、工资台账、人工费归集、成本记录、WBS 进度、计划任务实际进度、032～036 既有分区。

## 二、WBS 显式关联字段

核实结论：施工日志人员投入记录此前只有劳务组织关联（`company_id`、`team_id`），**没有** WBS 关联字段；本轮按任务书新增可选字段：

```python
# 输入模型
class LaborInput(_NormalizedInput):
    ...
    # 该人员投入记录关联的 WBS 施工任务（证据追溯，不修改任务进度/考勤/工资）
    wbs_task_id: str | None = Field(default=None, max_length=64)

# 存储模型
class LaborRecord(BaseModel):
    ...
    wbs_task_id: str | None = None
```

写入流程（`InMemorySiteLogRepository.set_labor_records`）：

```python
with self._lock:                      # 第一阶段：项目/日志存在性与可写状态
    self._require_project(project_id)
    self._writable(self._require_log(project_id, log_id))
resolved = [self._resolve_labor_org(project_id, item) for item in items]   # 锁外劳务组织校验
# 每条人员投入记录可关联一个 WBS 任务，未填写时保持为空；校验在锁外完成
for item in items:
    self._check_wbs(project_id, item.wbs_task_id)
with self._lock:                      # 第二阶段：全部校验通过后原子写入
    ...
    log.labor_records = [LaborRecord(id=_new_id("lb"), **item.model_dump()) for item in resolved]
```

要求满足情况：

- 校验在施工日志/劳务仓储业务锁之外执行（`_check_wbs` 回调 WBS lookup），保持既有锁顺序约定。
- 全部校验（劳务组织、班组状态、公司一致性、WBS 归属）完成后才进入写入阶段；任一失败不产生部分记录（有专项测试覆盖：请求内首条合法、第二条非法时日志 `labor_records` 保持为空）。
- 任务不存在或不属于当前项目抛 `BusinessRuleError`（HTTP 422）；WBS 校验能力不可用时明确失败。
- 不从同一日志 WorkItem、班组名称、工种、人数或地点推断任务归属；未关联 WBS 的记录不归入任何计划任务。

## 三、项目与任务隔离方式

```
施工计划任务 ScheduleTask.wbs_task_id
  == LaborRecord.wbs_task_id（施工日志人员投入记录，精确相等）
  且 SiteLog.project_id == project_id
```

- 接口先校验 `project_id`、`plan_id`、`task_id` 真实归属（沿用既有 `execution_evidence()` 校验链）。
- 闭包只枚举当前项目 `list_raw_logs(project_id)` 并复核 `log.project_id == project_id`。
- 同一班组参与多个 WBS 任务时，只展示显式关联当前任务的记录（专项测试 `test_execution_evidence_labor_wbs_isolation`）。
- 同一日志多班组、多工种、多条记录逐条保留，不合并。
- 查询异常直接向上抛出，不伪装为空；能力未接入、未关联 WBS 时 `labor_traceability` 明确返回原因。

## 四、劳务投入数据真实来源

| 字段 | 来源 |
| --- | --- |
| `usage_record_id` | `SiteLog.labor_records[].id`（`LaborRecord.id`） |
| `site_log_id`、`log_no`、`log_date`、`log_title` | `SiteLog.id / log_no / log_date / title` |
| `company_id`、`labor_company`、`team_id`、`team`、`trade` | `LaborRecord` 原值 |
| `attendance_count`、`working_count`、`absence_count` | `LaborRecord` 原值（整数，不做换算） |
| `work_content`、`remark` | `LaborRecord` 原值 |
| `company_profile` | `LaborCompany`：`id / code / name / credit_code / qualification_level / status` |
| `team_profile` | `Team`：`id / code / name / company_id / leader / trade / work_area / status` |

组织档案状态判定（公司与班组分别独立判定）：

| 情形 | `*_profile_status` | 说明文案 |
| --- | --- | --- |
| 填写了组织 ID 且档案查询成功 | `linked` | 已关联劳务公司/班组档案 |
| 记录未填写组织 ID | `unlinked` | 投入记录未关联劳务公司/班组档案 |
| 档案不存在或不属于当前项目（`NotFoundError`） | `unlinked` | 劳务公司/班组档案不存在或不属于当前项目 |
| 档案查询抛出其他异常 | `unavailable` | 劳务公司/班组档案暂不可查询：<原始异常信息> |

三种状态分别计数（`labor_linked_company_count` / `labor_unlinked_company_count` / `labor_unavailable_company_count`，班组同构），不可查询不会被计为“未关联”或“无记录”。

人数口径：`attendance_count`、`working_count`、`absence_count` 仅为施工日志现场记录，前端与 `labor_traceability` 均明确说明其不等同于正式考勤结果、工资结算人数或人工费。

## 五、只读边界

- 未自动生成考勤记录、工资或人工费成本，未将工资分配至 WBS。
- 未修改劳务公司、班组、人员档案，未修改工资台账、人工费归集或成本记录。
- 未修改施工计划进度或 WBS 进度，未把施工日志人数当作正式考勤或工资依据。
- 未新增数据库迁移、ORM、业务表、索引、触发器或 RLS；未执行 Alembic upgrade / downgrade；未连接未经授权的业务数据库。
- 继续使用现有 InMemory Repository 与只读 lookup 模式；查询前后劳务公司、班组、施工日志均不变（有专项测试覆盖）。

## 六、专项测试结果

### 后端（`pytest tests/test_schedule.py -k labor`）

**16 passed**。

| 测试 | 覆盖要求 |
| --- | --- |
| `test_execution_evidence_labor_explicit_link` | 1 显式 WBS 关联正常展示（真实 TestClient 校验 JSON 全字段，含公司与班组只读摘要） |
| `test_execution_evidence_labor_multi_teams_same_log` | 2 同一日志多班组、多工种 |
| `test_execution_evidence_labor_multi_logs_same_team` | 3 同一班组多条投入记录（多日志） |
| `test_execution_evidence_labor_wbs_isolation` | 4 不同 WBS 任务隔离（同一班组跨任务） |
| `test_execution_evidence_labor_project_isolation` | 5 不同项目隔离 |
| `test_labor_records_reject_missing_wbs` | 6 不存在的 WBS 任务拒绝关联，且无部分写入 |
| `test_labor_records_reject_cross_project_wbs` | 7 跨项目 WBS 任务拒绝关联（422） |
| `test_labor_records_legacy_without_wbs` | 8 旧记录未填写 WBS 兼容 |
| `test_labor_records_unlinked_not_attributed` | 9 未关联 WBS 的记录不被错误归属 |
| `test_execution_evidence_labor_company_missing` | 10 劳务公司档案缺失 |
| `test_execution_evidence_labor_team_missing` | 11 班组档案缺失 |
| `test_execution_evidence_labor_org_unavailable` | 12 劳务组织查询异常不伪装为空（真实 TestClient，注入仓储异常） |
| `test_execution_evidence_labor_lookup_failure_not_faked` | 查询异常向上抛出，不伪装为空记录 |
| `test_execution_evidence_labor_counts_accurate` | 13 出勤/在岗/缺勤人数与原始字段准确 |
| `test_execution_evidence_labor_read_only` | 14 查询前后劳务公司、班组、施工日志不变 |
| `test_execution_evidence_labor_capability_missing` | 能力未接入时明确返回不可用原因 |

第 15 项“真实 TestClient 调用执行证据接口并校验最终 JSON”由 1/2/3/4/5/8/9/12/13/14 共 10 项覆盖。第 10、11 项因写入层本身会拒绝不存在的公司/班组关联，改用仓储注入只读快照模拟历史记录中的失效组织引用（仍经 `execution_evidence()` 完整校验链）。

### 前端（`vitest run tests/components/schedule-workspace.test.tsx`）

**103 passed**（原 89 + 新增 14）。

| 测试 | 覆盖要求 |
| --- | --- |
| 劳务投入证据正常展示日志、公司、班组与工种 | 正常展示 |
| 人数按原始值展示 | 人数展示 |
| 多班组多工种记录逐条展示 | 多班组、多工种 |
| 多施工日志分组展示 | 多日志 |
| 未关联劳务组织时显示提示 | 组织未关联 |
| 组织档案缺失时显示不存在原因 | 组织档案缺失 |
| 组织查询异常时显示暂不可查询 | 组织查询异常 |
| 无劳务证据时显示空状态 | 空状态 |
| 劳务证据查询失败时提供重试 | 错误重试 |
| 项目切换时清空旧劳务证据 | 项目切换清空 |
| 任务切换时清空旧劳务证据 | 任务切换清空 |
| 计划切换时清空旧劳务证据 | 计划切换清空 |
| 迟到劳务证据响应不覆盖当前任务 | 迟到响应隔离 |
| 032—036 既有分区无回归 | 032～036 无回归 |

## 七、全量测试与静态检查结果

| 检查 | 结果 |
| --- | --- |
| 后端全量 `pytest` | **1354 passed**（036 后基线 1338，新增 16） |
| 前端全量 `vitest run` | **43 files / 709 tests passed**（原 695 + 14） |
| `ruff check app tests`（CI 同命令） | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | 构建成功（Static 页面全部生成） |

说明：后端全量 1354 passed 的统计在修正 `test_execution_evidence_labor_counts_accurate` 断言顺序与 1 处 E501 行之前完成；修正后已重跑 `-k labor` 专项（16 passed）与 `ruff check app tests`（All checks passed），修正内容仅涉及该测试的断言写法与换行，不涉及业务逻辑。

## 八、CI 运行结果（headSha `5ad1044`）

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51894609625` | api-test / worker-test / compose-validate | success（attempt 1） |
| frontend-ci | `51894609596` | web-check | success（attempt 1） |

## 九、已知限制

- 劳务投入记录的 WBS 关联需在现场录入施工日志人员投入时显式选择；历史记录未填写 `wbs_task_id` 时不会出现在任何计划任务的劳务证据中（有意为之，不做推断）。
- 劳务公司与班组只读摘要仅包含组织基础字段（编号、名称、信用代码、资质等级、状态、班组长、作业区域），不含人员名单、考勤明细与工资数据。
- 写入层会拒绝不存在的劳务公司/班组关联，因此“组织档案缺失”场景通过只读快照模拟；实际生产数据中若存在组织档案被删除的历史引用，读取路径会标记为 `unlinked` 并给出原因。
- 人数合计为各条记录原值直接相加，未按班组或工种去重，不作为考勤或工资口径。
- 本轮未验证生产环境数据库持久化、真实身份与权限体系（项目仍使用 InMemory Repository 与测试身份），相关能力未在本报告中被声明为已通过。
