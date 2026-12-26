# P1-INTEGRATION-035：施工计划任务与材料实际消耗证据联动

- 功能提交：`15eac486aa44c384ff1c4e03604ec790327f5474`
  `feat(schedule): link material consumption as execution evidence (P1-INTEGRATION-035)`
- 复用接口：`GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence`
  （033/034 既有接口扩展，未新增路由）

## 一、实际修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/schedule.py` | 新增 `MaterialEvidence*` 快照模型与 `MaterialEvidenceLookup` 查询协议；`ExecutionEvidence` 扩展 18 个材料证据字段；`InMemoryScheduleRepository` 注入 `material_lookup`；新增 `_material_evidence()`，在计划锁之外调用 |
| `apps/api/app/main.py` | 装配惰性闭包 `_material_evidence()`，复用 `material_cost_service.list_records/list_reversals`、`site_material_trace_service.site_log_trace`、`site_log_repository.list_raw_logs` 只读方法 |
| `apps/api/tests/test_schedule.py` | 新增 15 项 035 专项测试（复用 `tests/test_material_cost_fix01.py` 既有造数夹具） |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceMaterialSource/Movement/Usage/Log/Reversal/Allocation` 类型；`ScheduleExecutionEvidence` 扩展 18 字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `MaterialEvidenceSection` 分区：归集汇总、按日志分组的使用记录、出库流水与来源分配追溯、归集记录与冲正历史 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 证据夹具补齐 035 字段；新增 12 项 035 专项测试 |

未修改：材料成本归集与冲正业务规则、库存、采购、施工日志、WBS 进度、计划任务实际进度。

## 二、真实数据关联链路

```
施工计划任务 ScheduleTask.wbs_task_id
  → MaterialCostAllocationRecord.wbs_task_id（精确相等，且 project_id 一致）
  → MaterialCostReversalRecord.wbs_task_id（精确相等，且 project_id 一致）
  → 归集记录 site_log_id → SiteLog（同项目、同 WBS 任务的使用记录）
  → UsageTrace.links[] → 库存出库流水 Movement
  → Movement.sources[] → 库存来源分配 Allocation
  → 来源分配 inbound_movement_id → 入库流水
  → 来源分配 receipt_id → 材料入库单
  → 来源分配采购追溯 procurement.order_id / order_code → 采购订单
```

| 层级 | 关联字段 | 数据来源 |
| --- | --- | --- |
| 归集记录 | `wbs_task_id` | `material_cost_service.list_records(project_id)` |
| 冲正记录 | `wbs_task_id` + `original_allocation_id` | `material_cost_service.list_reversals(project_id)` |
| 施工日志 | `SiteLog.material_records[].wbs_task_id` | `site_log_repository.list_raw_logs(project_id)` |
| 使用记录与出库追溯 | `UsageTrace.wbs_task_id`、`UsageTrace.links[]` | `site_material_trace_service.site_log_trace(project_id, site_log_id)` |
| 来源分配与采购追溯 | `MovementTrace.sources[]`、`source.procurement` | 同上（`site_log_trace` 已含完整追溯） |

同一条使用记录的多条出库流水、同一出库流水的多个来源分配逐条保留，不合并为单一采购来源。关联只使用显式字段，不按材料名称、规格、数量、供应商、日期或施工地点推测 WBS 归属。

## 三、字段来源

### 归集记录（`material_allocations[]`）

| 字段 | 来源 |
| --- | --- |
| `record_id`、`site_log_id`、`log_no`、`log_date`、`usage_record_id` | `MaterialCostAllocationRecord` |
| `movement_id`、`movement_document_id`、`movement_document_code` | 同上 |
| `allocation_id`、`request_id`、`requested_quantity` | 同上 |
| `material_id`、`material_code`、`material_name`、`specification`、`unit` | 同上 |
| `wbs_task_id`、`wbs_task_code`、`wbs_task_name` | 同上 |
| `inbound_movement_id`、`warehouse_id`、`warehouse_name` | 同上 |
| `quantity`、`unit_price`、`tax_rate`、`amount`、`price_source` | 同上（Decimal 原值） |
| `subject_id`、`subject_code`、`subject_name` | 同上 |
| `order_id`、`order_code`、`order_line_id`、`procurement_receipt_id`、`receipt_id`、`note` | 同上 |
| `created_at` | 同上 |
| `reversed_quantity`、`remaining_quantity`、`reversed_amount`、`remaining_amount` | 由冲正记录汇总计算（Decimal） |
| `reversals[]` | `MaterialCostReversalRecord`（`reversal_id`、`quantity`、`amount`、`reason`、`unit_price`、`tax_rate`、`created_at`） |

### 使用记录与追溯（`material_logs[].usages[].movements[].sources[]`）

- 使用记录：`UsageTrace` 的 `usage_record_id`、`material_id`、`material_code`、`material_name`、`specification`、`unit`、`usage_location`、`used_quantity`、`issued_quantity`、`difference_quantity`、`traceable`、`untraceable_reason`
- 出库流水：`MovementTrace` 的 `movement_id`、`movement.document_id/document_code`、`warehouse_id/name`、`quantity`、`date`、`linked_quantity`、`allocation_status`、`traceable`、`untraceable_reason`
- 来源分配：`AllocationTrace` 的 `allocation_id`、`inbound_movement_id`、`receipt_id`、`allocated_quantity`、`status`、`traceable`、`untraceable_reason`；采购追溯取 `procurement.order_id`、`procurement.order_code`、`procurement.procurement_receipt_id`
- 来源层 `order_line_id` 因追溯模型未暴露采购明细 ID，固定为空串，不做推断

## 四、数量和金额口径

严格区分以下口径，互不替代：

| 口径 | 字段 | 含义 |
| --- | --- | --- |
| 登记使用数量 | `material_registered_usage_quantity` | 施工日志登记的使用数量合计 |
| 库存出库数量 | `material_issued_quantity` | 出库流水数量合计 |
| 已核实来源数量 | `material_verified_source_quantity` | 可追溯来源分配数量合计 |
| 已归集数量 | `material_allocated_quantity` | 归集记录数量合计（冲正前） |
| 已冲正数量 | `material_reversed_quantity` | 冲正数量合计 |
| 剩余有效数量 | `material_remaining_effective_quantity` | 归集数量减冲正数量 |
| 来源不可追溯数量 | `material_untraceable_quantity` | 使用记录标记不可追溯的登记数量 |
| 金额不可核实数量 | `material_unverifiable_amount_quantity` | 无价格依据的归集数量 |

金额一律使用现有 `Decimal` 原值序列化为字符串，不转浮点、不重新计算。`price_source` 为空或 `unavailable` 时前端显示“金额不可核实”，不显示 0 元，不使用材料目录价推算。采购订单金额、入库金额、库存数量与材料实际消耗成本为不同口径，不混用。

## 五、冲正计算口径

- 原归集记录始终保留，冲正记录作为不可变记录单独展示。
- `reversed_quantity` = 该归集记录关联冲正记录 `quantity` 之和；`reversed_amount` = 冲正记录 `amount` 之和。
- `remaining_quantity` = `quantity - reversed_quantity`；`remaining_amount` = `amount - reversed_amount`。
- 冲正记录只按 `wbs_task_id` 与当前项目过滤，不重复扣减；冲正记录不计入新增材料消耗。
- 全部冲正后剩余数量与金额为 0，原归集记录仍保留。

## 六、专项测试结果

### 后端（`pytest tests/test_schedule.py -k material`）

**15 passed**，全部通过真实 `TestClient` 调用执行证据 API 校验最终 JSON。

| 测试 | 覆盖要求 |
| --- | --- |
| `test_execution_evidence_material_allocation_chain` | 当前 WBS 任务查询归集记录、链路字段完整 |
| `test_execution_evidence_material_wbs_isolation` | 不同 WBS 任务隔离 |
| `test_execution_evidence_material_project_isolation` | 不同项目隔离 |
| `test_execution_evidence_material_multi_usages_same_log` | 同一施工日志多条材料使用记录 |
| `test_execution_evidence_material_multi_movements` | 同一使用记录多条出库流水 |
| `test_execution_evidence_material_multi_sources` | 同一出库流水多条来源分配 |
| `test_execution_evidence_material_multiple_procurement_sources` | 多个采购来源完整追溯 |
| `test_execution_evidence_material_unpriced_not_zero` | 采购来源缺失时来源不可追溯、不显示 0 元 |
| `test_execution_evidence_material_partial_reversal` | 部分冲正数量与金额计算 |
| `test_execution_evidence_material_full_reversal` | 全部冲正后剩余为零、原记录保留 |
| `test_execution_evidence_material_reversal_not_double_counted` | 多次冲正不重复扣减 |
| `test_execution_evidence_material_read_only` | 查询前后归集、冲正、施工日志、库存、任务均不变 |
| `test_execution_evidence_material_lookup_failure_not_faked` | 查询异常不伪装成无材料消耗记录 |
| `test_execution_evidence_material_capability_missing` | 查询能力未接入明确说明 |
| `test_execution_evidence_material_without_wbs_link` | 未关联 WBS 任务明确说明，不推测归属 |

### 前端（`vitest run tests/components/schedule-workspace.test.tsx`）

**75 passed**（原 63 + 新增 12）。

| 测试 | 覆盖要求 |
| --- | --- |
| 材料消耗证据正常展示 | 正常展示 |
| 多条材料使用记录与多条出库流水逐条展示 | 多记录、多出库 |
| 同一出库流水多采购来源分别展示 | 多采购来源 |
| 采购来源缺失时显示采购来源不可追溯 | 来源缺失 |
| 金额不可核实时不显示为 0 元 | 金额不可核实 |
| 部分冲正展示冲正数量、金额与剩余有效 | 部分冲正 |
| 全部冲正后显示已全部冲正 | 全部冲正 |
| 无材料证据时显示空状态 | 空状态 |
| 材料证据查询失败时提供重试 | 错误重试 |
| 项目切换时清空旧材料证据 | 项目切换清空 |
| 任务切换时清空旧材料证据 | 任务切换清空 |
| 迟到材料证据响应不覆盖当前任务 | 迟到响应隔离 |

032 施工日志、033 进度历史与三类原始证据 ID、034 试验检测分区用例全部通过，无回归。

## 七、全量测试与静态检查结果

| 检查 | 结果 |
| --- | --- |
| 后端全量 `pytest` | **1322 passed**（034 后基线 1307，新增 15） |
| 前端全量 `vitest run` | **43 files / 681 tests passed**（原 669 + 12） |
| `ruff check .` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | `✓ Compiled successfully` |

## 八、CI 运行结果（headSha `15eac48`）

| 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | `51883896877` | api-test / worker-test / compose-validate | success（attempt 1） |
| frontend-ci | `51883896836` | web-check | success（attempt 1） |

## 九、数据库及授权边界

- 继续使用现有 InMemory Repository 与已授权只读查询结构。
- 未新增数据库迁移、ORM 模型、业务表、索引、触发器或 RLS；未执行 Alembic upgrade / downgrade。
- 未连接任何未经授权的业务数据库，未扩大数据库实施授权范围。
- 未修改材料成本归集/冲正业务规则，未新增写入入口，未自动创建材料成本、付款、发票或结算。
- 未修改库存数量、施工日志、采购订单、WBS 进度，未根据材料消耗推算工程完成率。

## 十、已知限制

1. 来源层采购明细 ID（`order_line_id`）在追溯模型中未暴露，固定为空串；归集记录层已提供真实 `order_line_id`。
2. 来源不可追溯时，`traceable` 由追溯服务判定；仅“采购来源缺失”时来源分配本身仍可追溯，采购订单字段为空并由前端显示“采购来源不可追溯”。
3. 未归集但已登记使用或出库的物料通过 `material_logs` 展示；未登记到任何施工日志物料使用记录的库存消耗不属于 WBS 任务证据，不展示。
4. 冲正金额使用冲正记录自身的 `amount`，与原归集金额的关系由数据本身保证，不在查询侧重算单价。
