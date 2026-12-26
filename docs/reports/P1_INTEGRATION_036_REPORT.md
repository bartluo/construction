# P1-INTEGRATION-036：施工计划任务与设备实际投入证据联动

- 功能提交：`d9152e1`（`feat(schedule): link equipment usage as execution evidence (P1-INTEGRATION-036)`）
- 测试格式修复提交：`932b3de`（`style(api): fix line length in schedule equipment tests (P1-INTEGRATION-036)`）
- 复用接口：`GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence`
  （033～035 既有接口扩展，未新增路由）

## 一、实际修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/site_log.py` | 施工日志设备投入记录增加可选 `wbs_task_id`：`EquipmentInput`（输入模型）与 `EquipmentRecord`（存储模型）各 1 字段；`set_equipment_records` 在锁外对每条记录执行既有 `_check_wbs(project_id, wbs_task_id)` 校验 |
| `apps/api/app/modules/schedule.py` | 新增 `EquipmentEvidenceProfile`、`EquipmentEvidenceRecord`、`EquipmentEvidence` 快照模型与 `EquipmentEvidenceLookup` 查询协议；`ExecutionEvidence` 扩展 11 个设备证据字段；`InMemoryScheduleRepository.__init__` 注入 `equipment_lookup`；新增 `_equipment_evidence()`，在计划锁之外调用 |
| `apps/api/app/main.py` | 装配惰性闭包 `_equipment_evidence()`：按 `site_log_repository.list_raw_logs(project_id)` 中设备投入记录的显式 `wbs_task_id` 精确匹配，设备档案经 `equipment_repository.get_equipment(project_id, equipment_id)` 只读查询 |
| `apps/api/tests/test_schedule.py` | 新增 16 项 036 专项测试（含真实 `TestClient` 校验最终 JSON） |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceEquipmentProfile/Record` 类型；`ScheduleExecutionEvidence` 扩展 11 字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `EquipmentEvidenceSection` 分区：汇总指标、按施工日志分组的设备投入记录、设备档案状态提示 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 证据夹具补齐 036 默认字段；新增 14 项 036 专项测试 |

未修改：设备状态机、设备分配、维修、保养、检查记录、设备费用、WBS 进度、计划任务实际进度、032～035 既有分区。

## 二、WBS 显式关联字段及兼容策略

核实结论：施工日志设备投入记录此前**没有** WBS 关联字段（只有材料使用记录 `MaterialUseInput.wbs_task_id` 已有等价字段，本次未改动）。因此按任务书新增可选字段：

```python
# 输入模型
class EquipmentInput(_NormalizedInput):
    ...
    # 该设备投入记录关联的 WBS 施工任务（证据追溯，不修改任务进度/设备状态/费用）
    wbs_task_id: str | None = Field(default=None, max_length=64)

# 存储模型
class EquipmentRecord(BaseModel):
    ...
    wbs_task_id: str | None = None
```

校验点（`InMemorySiteLogRepository.set_equipment_records`）：

```python
for item in items:
    self._check_equipment(project_id, item.equipment_id)
    # 每条设备投入记录可关联一个 WBS 任务，未填写时保持为空
    self._check_wbs(project_id, item.wbs_task_id)
```

兼容策略：

- `wbs_task_id` 可选，未填写时为 `None`；旧请求体、旧记录无需迁移即可继续读写。
- 填写时复用既有 `_check_wbs`：任务不存在或不属于当前项目抛 `BusinessRuleError`（HTTP 422），WBS 校验能力不可用时同样明确失败，不静默接受。
- 不允许跨项目关联；不按同一日志 WorkItem、设备名称、设备编号、施工地点或日期推断 WBS。
- 不把设备投入记录自动转成设备使用台账或设备费用记录；不改变设备状态机与设备管理业务规则。
- 未新增数据库迁移、ORM 模型、表、索引、触发器或 RLS。

## 三、项目和任务隔离方式

```
施工计划任务 ScheduleTask.wbs_task_id
  == SiteLogEquipmentUsage.wbs_task_id（施工日志设备投入记录，精确相等）
  且 SiteLog.project_id == project_id
```

- 接口先校验 `project_id`、`plan_id`、`task_id` 真实归属（沿用既有 `execution_evidence()` 校验链）。
- 闭包只枚举当前项目 `list_raw_logs(project_id)` 的日志，并再次校验 `log.project_id == project_id`，不同项目的设备投入记录不会串入。
- 只展示当前 WBS 任务的显式关联记录；其他 WBS 任务、未填写 WBS 的记录不归入任何计划任务。
- 不按 `equipment_id` 单独推断 WBS 归属：同一设备在多条日志/多个任务下的投入记录互不串扰。
- 一个日志多台设备、同一设备多条投入记录均逐条保留，不做合并。
- 查询异常直接向上抛出，不伪装为空记录；能力未接入时 `equipment_traceability` 明确返回“设备投入证据查询能力未接入”。

## 四、设备投入数据真实来源

| 字段 | 来源 |
| --- | --- |
| `usage_record_id` | `SiteLog.equipment_records[].id`（`EquipmentRecord.id`） |
| `site_log_id`、`log_no`、`log_date`、`log_title` | `SiteLog.id / log_no / log_date / title` |
| `equipment_id`、`equipment_name`、`equipment_no` | `EquipmentRecord` 原值 |
| `usage_location` | `EquipmentRecord.usage_location` |
| `machine_shift`、`usage_hours` | `EquipmentRecord` 的 `Decimal` 原值（`_quantity` 校验，台班 2 位小数） |
| `work_status`、`fault_status`、`remark` | `EquipmentRecord` 原值 |
| `profile_status` / `profile_unavailable_reason` | 设备档案查询结果判定，见下表 |
| `profile`（只读摘要） | `Equipment`：`id / code / name / category / model / specification / unit / status / current_location / source / owner_unit` |

设备档案状态判定（三种状态明确区分）：

| 情形 | `profile_status` | 说明文案 |
| --- | --- | --- |
| 记录填写了 `equipment_id` 且档案查询成功 | `linked` | 已关联设备档案，展示只读摘要 |
| 记录未填写 `equipment_id` | `unlinked` | 投入记录未关联设备档案 |
| 档案不存在或不属于当前项目（`NotFoundError`） | `unlinked` | 设备档案不存在或不属于当前项目 |
| 档案查询抛出其他异常 | `unavailable` | 设备档案暂不可查询：<原始异常信息> |

`linked / unlinked / unavailable` 分别计数（`equipment_linked_profile_count` / `equipment_unlinked_profile_count` / `equipment_unavailable_profile_count`），不可查询不会被计为“未关联”或“无记录”。

`machine_shift`、`usage_hours` 与合计值均以 `Decimal` 原值序列化为字符串，不转浮点、不重算。

## 五、只读边界

本轮仅增加“设备投入记录 WBS 显式关联能力”和“计划任务设备投入证据查询能力”，未执行任何写入扩展：

- 未自动创建设备使用记录或设备费用。
- 未修改设备档案状态、设备分配、维修、保养、检查记录。
- 未按台班或时长自动生成租赁费、维修费或其他成本。
- 未修改 WBS 进度、计划任务实际进度或完成率。
- 未将设备投入数量或台班解释为工程量。
- 未新增数据库迁移、ORM、业务表、索引、触发器或 RLS；未执行 Alembic upgrade / downgrade；未连接未经授权的业务数据库。
- 继续使用现有 InMemory Repository 与只读 lookup 模式；查询前后设备档案、设备管理记录、施工日志、计划任务均不变（有专项测试覆盖）。

## 六、专项测试结果

### 后端（`pytest tests/test_schedule.py -k equipment`）

**16 passed**。

| 测试 | 覆盖要求 |
| --- | --- |
| `test_execution_evidence_equipment_explicit_link` | 1 显式 WBS 关联正常展示（真实 TestClient 校验 JSON 全字段） |
| `test_execution_evidence_equipment_multi_assets_same_log` | 2 同一日志多台设备 |
| `test_execution_evidence_equipment_multi_logs` | 3 同一设备多条投入记录（多日志） |
| `test_execution_evidence_equipment_wbs_isolation` | 4 不同 WBS 任务隔离 |
| `test_execution_evidence_equipment_project_isolation` | 5 不同项目隔离 |
| `test_equipment_records_reject_missing_wbs` | 6 不存在的 WBS 任务拒绝关联（422） |
| `test_equipment_records_reject_cross_project_wbs` | 7 跨项目 WBS 任务拒绝关联（422） |
| `test_equipment_records_legacy_without_wbs` | 8 未填写 WBS 的旧记录兼容 |
| `test_equipment_records_other_wbs_not_attributed` | 9 未关联 WBS 的设备投入不被错误归属 |
| `test_execution_evidence_equipment_profile_missing` | 10 设备档案不存在时明确显示 |
| `test_execution_evidence_equipment_profile_unavailable` | 11 设备档案查询异常不伪装为空 |
| `test_execution_evidence_equipment_lookup_failure_not_faked` | 查询异常向上抛出，不伪装为空记录 |
| `test_execution_evidence_equipment_decimal_precision` | 12 台班与时长 Decimal 精度保持 |
| `test_execution_evidence_equipment_read_only` | 13/14 查询前后设备档案、设备管理记录、施工日志、计划任务均不变 |
| `test_execution_evidence_equipment_capability_missing` | 能力未接入时明确返回不可用原因 |
| `test_execution_evidence_equipment_without_wbs_link` | 计划任务未关联 WBS 时明确说明，不推测归属 |

第 15 项要求“真实 TestClient 调用执行证据接口并校验最终 JSON”由 1/2/3/4/5/8/9/10/11/12/13 共 11 项覆盖（均为真实 `TestClient` 调用 + 最终 JSON 断言）。

### 前端（`vitest run tests/components/schedule-workspace.test.tsx`）

**89 passed**（原 75 + 新增 14）。

| 测试 | 覆盖要求 |
| --- | --- |
| 设备投入证据正常展示日志、设备与状态 | 正常展示 |
| 多条设备投入记录逐条展示 | 多记录 |
| 多施工日志分组展示 | 多日志 |
| 台班与使用时长按原精度展示 | 台班与时长显示 |
| 未关联设备档案时显示提示 | 档案缺失 |
| 设备档案不存在时显示不可查询原因 | 档案不存在 |
| 设备档案查询异常时显示暂不可查询 | 档案不可查询 |
| 无设备投入证据时显示空状态 | 空状态 |
| 设备证据查询失败时提供重试 | 错误重试 |
| 项目切换时清空旧设备证据 | 项目切换清空 |
| 任务切换时清空旧设备证据 | 任务切换清空 |
| 迟到设备证据响应不覆盖当前任务 | 迟到响应隔离 |
| 未关联 WBS 的设备投入不归入计划任务 | 未关联 WBS 不归属 |
| 032—035 既有分区无回归 | 032～035 无回归 |

## 七、全量测试与静态检查结果

| 检查 | 结果 |
| --- | --- |
| 后端全量 `pytest` | **1338 passed**（035 后基线 1322，新增 16） |
| 前端全量 `vitest run` | **43 files / 695 tests passed**（原 681 + 14） |
| `ruff check app tests`（CI 同命令） | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | 构建成功（Static 页面全部生成） |

## 八、CI 运行结果

| 工作流 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| backend-ci（功能提交） | `51888731068` | `d9152e1` | api-test | **failure**（Ruff E501，`tests/test_schedule.py` 8 处超长行） |
| backend-ci（功能提交） | `51888731068` | `d9152e1` | worker-test / compose-validate | success |
| frontend-ci（功能提交） | `51888731047` | `d9152e1` | web-check | success（attempt 1） |
| backend-ci（格式修复后） | `51889199278` | `932b3de` | api-test / worker-test / compose-validate | success（attempt 1） |

说明：首次 backend-ci 失败原因为本地仅对 `app` 执行 Ruff，CI 实际执行 `ruff check app tests`，测试文件新增代码存在 8 处超过 100 列的行。已在 `932b3de` 修复并重新推送，backend-ci 全 Job 通过；frontend-ci 在 `d9152e1` 已通过，格式修复只涉及后端测试文件，未触发前端重新构建。

## 九、已知限制

- 设备投入记录的 WBS 关联需在现场录入施工日志设备投入时显式选择；历史记录未填写 `wbs_task_id` 时不会出现在任何计划任务的设备证据中（有意为之，不做推断）。
- 设备档案只读摘要只包含档案基础字段（编号、名称、类别、型号、规格、单位、状态、当前位置、来源、权属单位），不包含设备维修、保养、检查、分配历史。
- 前端“设备实际投入证据”分区以 `equipment_records` 为准渲染；汇总数字直接采用后端返回值，前端不重新计算台班/时长合计。
- 本轮未验证生产环境数据库持久化、真实身份与权限体系（项目仍使用 InMemory Repository 与测试身份），相关能力未在本报告中被声明为已通过。
- 未执行 Alembic upgrade / downgrade，未连接任何未经授权的业务数据库。
