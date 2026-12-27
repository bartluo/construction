# P1-INTEGRATION-039 交付报告：分包工程计量与施工计划执行证据联动

## 1. 任务目标

建立只读证据链：

**分包合同清单 → 分包工程量申报与计量 → 显式 WBS 任务关联 → 施工计划任务执行证据**

让施工计划任务能够查询与其 WBS 任务显式关联的分包计量记录，为项目负责人提供现场计量履约证据。本轮只新增关联字段与只读证据查询，不修改任何原始业务记录。

## 2. 实现范围

### 2.1 分包计量显式 WBS 关联

| 变更点 | 说明 |
| --- | --- |
| `MeasurementInput.wbs_task_id` | 可选字段，`min_length=1, max_length=64`；不传时行为与历史完全一致 |
| `SubcontractMeasurement.wbs_task_id` | 新增 `str \| None = None`，查询与 JSON 序列化均保留 |
| `_resolve_measurement_wbs()` | 新增私有方法，**在仓储锁之外**调用 WBS Lookup，校验任务存在且属于当前项目 |
| `create_measurement()` | 两阶段：锁外 WBS 校验 → 锁内幂等/合同/清单/超量校验与原子写入 |
| `correct_measurement()` | 更正记录严格继承原记录 `wbs_task_id`，不允许改挂到其它 WBS |

关键实现（[subcontract.py](file:///d:/construction/apps/api/app/modules/subcontract.py)）：

```python
def _resolve_measurement_wbs(self, project_id: str, wbs_task_id: str | None) -> str | None:
    """锁外校验计量关联的 WBS 任务归属，返回已校验的任务 ID；必须在 `_lock` 之外调用。"""
    if not wbs_task_id:
        return None
    if self._wbs is None:
        raise BusinessRuleError("WBS 任务校验不可用，无法关联 WBS 任务")
    wbs = self._lookup_ok(project_id, self._wbs, wbs_task_id)
    wbs_project = self._attr(wbs, "project_id", default=None)
    if wbs_project is not None and wbs_project != project_id:
        raise BusinessRuleError("关联 WBS 任务不属于当前项目")
    return wbs_task_id
```

- 不存在的 WBS、跨项目 WBS 均被拒绝，且不产生任何计量记录（无部分写入）。
- 不通过合同名称、清单名称、施工部位、文字描述或日期推断 WBS 归属。
- 保持原有 Decimal 精度（`_qty` / `_round_qty`，ROUND_HALF_UP）、幂等键与失败无部分写入语义。
- 未改变分包计量审批状态机（`_MEASUREMENT_TRANSITIONS` 未修改）。

### 2.2 施工计划执行证据增加分包计量分区

`ScheduleRepository.execution_evidence()` 新增 `subcontract_*` 数据区：

- 计数：`subcontract_measurement_count`、`subcontract_confirmed_measurement_count`、`subcontract_pending_measurement_count`、`subcontract_returned_measurement_count`、`subcontract_rejected_measurement_count`、`subcontract_voided_measurement_count`、`subcontract_correction_count`；
- 明细：`subcontract_measurements: list[SubcontractMeasurementEvidenceRecord]`；
- 口径说明：`subcontract_traceability`。

每条记录字段：计量记录 ID/编号、合同 ID/编号/名称、分包单位 ID/名称、清单 ID/编码/名称/单位、`wbs_task_id`、申报期间、申报日期、申报/审核/确认工程量、确认金额、当前状态、`is_confirmed`、`correction_of` / `correction_of_code` / `is_correction`、创建时间。

关联规则严格为：

```text
measurement.project_id == project_id
measurement.wbs_task_id == schedule_task.wbs_task_id
```

不使用 `contract_id`、`item_id`、名称或描述代替 WBS 精确匹配（[main.py](file:///d:/construction/apps/api/app/main.py) `_subcontract_measurement_evidence`）。

### 2.3 证据状态与业务口径

- 证据区展示真实记录与真实状态，`submitted` / `reviewed` / `approved` 归入"处理中"，不描述为已确认计量。
- 只有 `status == "confirmed"` 的记录 `is_confirmed=True`，其 `confirmed_quantity` / `confirmed_amount` 才作为已确认数据展示；前端对非 confirmed 记录显示"未确认"。
- `returned` / `rejected` / `voided` 保留真实状态，不作为有效确认量。
- 更正记录保留 `correction_of` 与原记录关联，原记录与更正记录分别展示，本轮不设计跨记录净额累计规则。
- 计量数量不回写计划任务 `actual_percent`、实际完成量、实际开始/完成日期；不修改 WBS、施工日志、施工计划、合同或计量原始记录。

### 2.4 前端展示

[api-client.ts](file:///d:/construction/apps/web/src/lib/api-client.ts) 新增 `ScheduleExecutionEvidenceSubcontractMeasurement` 类型与 `subcontract_*` 字段。

[sections-execution.tsx](file:///d:/construction/apps/web/src/app/(app)/schedule/sections-execution.tsx) 新增 `SubcontractEvidenceSection`（位于"安全检查与隐患整改证据"之后）：

- 展示合同编号/名称、分包单位、清单编码/名称/单位、申报期间/日期、申报量、审核量、确认量、确认金额、WBS 任务、来源计量记录、创建时间；
- 已确认（`text-emerald-600`）与处理中/已退回/已拒绝/已作废（`text-amber-600`）视觉区分；
- 更正记录显示"更正记录｜更正来源 {编号}（{ID}）"；
- 空数据显示"关联 WBS 任务暂无分包计量记录"；查询失败显示错误文本并提供"重试查询现场执行证据"；
- 项目/计划/任务切换沿用既有 evidence 状态重置与请求隔离机制；
- 不新增任何计量编辑或审批入口。

## 3. 文件清单

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/subcontract.py` | `MeasurementInput.wbs_task_id`、`SubcontractMeasurement.wbs_task_id`、`_resolve_measurement_wbs`、`create_measurement` 两阶段写入、`correct_measurement` 继承 WBS |
| `apps/api/app/modules/schedule.py` | `SubcontractMeasurementEvidenceRecord`、`SubcontractMeasurementEvidence`、`SubcontractMeasurementEvidenceLookup`、`_subcontract_measurements_evidence`、`ExecutionEvidence` 新增字段、构造参数 `subcontract_lookup` |
| `apps/api/app/main.py` | `_subcontract_measurement_evidence` 闭包并注入 `subcontract_lookup` |
| `apps/api/tests/test_subcontract_measurement_evidence_039.py` | 新增专项测试 24 项 |
| `apps/web/src/lib/api-client.ts` | 新增类型与 `subcontract_*` 字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `SubcontractEvidenceSection` 并接入 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 夹具默认字段 + 新增专项 12 项 |

未新增数据库表、ORM、Alembic Migration、索引、触发器或 RLS；未修改任何既有迁移文件；未触碰 B1/B2/B3 数据库授权边界；未引入新的认证/RBAC 假设。

## 4. 接口变化

### 4.1 `POST /api/v1/projects/{project_id}/subcontracts/measurements`

请求体新增可选字段：

```json
{ "contract_id": "...", "item_id": "...", "period": "2026-05",
  "declared_quantity": "120.000", "wbs_task_id": "wbs_..." }
```

- 不传 `wbs_task_id`：与历史行为一致，记录 `wbs_task_id = null`。
- 传入不存在或跨项目 WBS：`422`，`message` 为"关联对象 … 不存在或不属于当前项目"/"关联 WBS 任务不属于当前项目"，且不产生记录。
- 响应中保留 `wbs_task_id`。

### 4.2 `GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence`

响应 `data` 新增：

```json
{
  "subcontract_measurement_count": 2,
  "subcontract_confirmed_measurement_count": 1,
  "subcontract_pending_measurement_count": 0,
  "subcontract_returned_measurement_count": 0,
  "subcontract_rejected_measurement_count": 0,
  "subcontract_voided_measurement_count": 0,
  "subcontract_correction_count": 1,
  "subcontract_measurements": [
    {
      "measurement_id": "sms_...", "measurement_code": "SM-0001",
      "contract_id": "...", "contract_code": "SC-0001", "contract_name": "主体施工分包合同",
      "party_id": "...", "party_name": "华建分包",
      "item_id": "...", "item_code": "BOQ-001", "item_name": "土方开挖", "unit": "m3",
      "wbs_task_id": "wbs_...", "period": "2026-05", "declared_date": "2026-05-06",
      "declared_quantity": "120.000", "reviewed_quantity": "115.000",
      "confirmed_quantity": "115.000", "confirmed_amount": "5750.00",
      "status": "confirmed", "is_confirmed": true,
      "correction_of": null, "correction_of_code": "", "is_correction": false,
      "created_at": "2026-05-06T08:00:00+00:00"
    }
  ],
  "subcontract_traceability": "..."
}
```

既有字段、响应 envelope、分页保持不变。

## 5. 测试

### 5.1 后端专项（新增）

命令（`apps/api`）：

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_subcontract_measurement_evidence_039.py -q -p no:warnings -o addopts=""
```

结果：**24 passed in 8.82s**

覆盖矩阵（要求 16 项，实际 24 项）：

| # | 要求 | 测试 |
| --- | --- | --- |
| 1 | 不传 `wbs_task_id` 保持兼容 | `test_measurement_without_wbs_keeps_legacy_behavior` |
| 2 | 合法 WBS 关联创建成功 | `test_measurement_with_valid_wbs_link` |
| 3 | 不存在的 WBS 被拒绝 | `test_measurement_with_unknown_wbs_rejected` |
| 4 | 其他项目 WBS 被拒绝 | `test_measurement_with_other_project_wbs_rejected` |
| 5 | 按 WBS 精确出现在对应任务证据 | `test_measurement_appears_in_matching_task_evidence` |
| 6 | 同项目其他 WBS 不出现 | `test_other_wbs_measurement_not_in_evidence` |
| 7 | 其他项目计量不出现 | `test_other_project_measurement_not_in_evidence` |
| 8 | 无 WBS 历史记录不被推断归属 | `test_legacy_measurement_without_wbs_not_attributed` |
| 9 | 各状态展示正确 | `test_non_confirmed_status_not_marked_confirmed[review/return/reject]`、`test_submitted_reviewed_approved_are_pending_not_confirmed`、`test_voided_status_preserved` |
| 10 | 只有 confirmed 为已确认 | `test_confirmed_measurement_marked_confirmed` |
| 11 | 更正记录关联正确、不重复累计 | `test_correction_keeps_original_wbs_and_relation` |
| 12 | 证据查询不改原始数据 | `test_evidence_query_does_not_mutate_records` |
| 13 | Lookup 失败无部分写入 | `test_wbs_lookup_failure_leaves_no_partial_write` |
| 14 | 并发/重复/幂等 | `test_measurement_idempotency_with_wbs`、`test_concurrent_duplicate_measurement_creates_one_record` |
| 15 | 多项目隔离与深拷贝 | `test_multi_project_isolation_and_deep_copy` |
| 附加 | 锁外校验（独立线程 RLock 探针 + 探针自检） | `test_wbs_lookup_runs_outside_repository_lock`、`test_probe_detects_lock_held` |
| 附加 | 任务未关联 WBS 的证据区 | `test_task_without_wbs_returns_empty_evidence` |
| 附加 | 仓储层证据分区按 WBS 过滤 | `test_schedule_evidence_partition_filters_by_wbs` |

全部使用真实 `create_app()`、`TestClient` 与 InMemory Repository；锁外校验由独立线程非阻塞获取 `RLock` 验证，不依赖代码注释。

### 5.2 回归测试

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_subcontract.py tests/test_schedule.py tests/test_site_log_subcontract_link.py tests/test_safety.py -q -p no:warnings -o addopts=""
```

结果：**238 passed in 105.79s**

### 5.3 后端全量

```powershell
& .venv/Scripts/python.exe -m pytest -p no:warnings --tb=short -q -o addopts=""
```

本机结果：**1393 passed, 3 failed, 14 errors**。失败与错误全部为需要真实外部服务的测试：

- `tests/test_b1_database.py`（14 errors）：本机 `localhost:5442` PostgreSQL 未运行，连接超时；
- `tests/test_infra_connections.py::test_real_postgresql_select_one`、`::test_real_redis_ping_and_roundtrip`：本机 PostgreSQL/Redis 未运行；
- `tests/test_health.py::test_readiness_checks_real_dependencies`：因 PostgreSQL/Redis 不可达返回 503。

排除上述外部依赖用例后的业务全量：

```powershell
& .venv/Scripts/python.exe -m pytest -p no:warnings --tb=short -q -o addopts="" `
  --ignore=tests/test_b1_database.py --ignore=tests/test_infra_connections.py `
  --deselect tests/test_health.py::test_readiness_checks_real_dependencies
```

结果：**1393 passed, 1 deselected in 286.34s**（上一基线 1386 passed，本轮新增专项 24 项；1393 = 1386 + 24 − 17 个被排除的外部依赖用例）。真实数据库/Redis 集成用例以 CI 结果为准。

### 5.4 静态检查

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `python -m ruff check app tests` | All checks passed! |
| Mypy | `python -m mypy app` | Success: no issues found in 72 source files |

### 5.5 前端

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 039 专项 | `vitest run --no-file-parallelism tests/components/schedule-workspace.test.tsx -t "P1-INTEGRATION-039"` | **12 passed** |
| 前端全量 | `vitest run` | **43 files / 736 tests passed**（基线 724，新增 12） |
| ESLint | `eslint .` | 通过 |
| TypeScript | `tsc --noEmit` | 通过 |
| Next.js Build | `next build` | 通过（`/schedule` 20.8 kB） |

前端专项覆盖：正常展示、多条记录、处理中状态不显示为已确认、已退回/已拒绝/已作废保留真实状态、更正关联、空状态、错误+重试（且不静默为空）、项目切换清空、计划切换清空、任务切换清空、迟到响应隔离、032—038 既有分区无回归。

## 6. Git 与 CI

| 项 | 值 |
| --- | --- |
| 功能提交 | `611bbcc` — `feat(schedule): link subcontract measurement evidence (P1-INTEGRATION-039)` |
| 报告提交 | `7d63af8` — `docs(reports): add P1-INTEGRATION-039 delivery report` |
| backend-ci Run ID | `52033183788`（attempt 1，conclusion: success） |
| backend-ci Jobs | api-test: success / worker-test: success / compose-validate: success |
| frontend-ci Run ID | `52033183743`（attempt 1，conclusion: success） |
| frontend-ci Jobs | web-check: success |

## 7. 未覆盖事项与真实限制

1. 本机无 PostgreSQL/Redis，`test_b1_database.py`、`test_infra_connections.py` 与 `test_health.py::test_readiness_checks_real_dependencies` 未在本机通过，依赖 CI 环境验证；本轮未修改这些文件或数据库边界。
2. 证据区不设计跨记录净额累计规则：原记录与更正记录的 `confirmed_quantity` / `confirmed_amount` 分别如实展示，项目负责人需结合 `correction_of` 核对。
3. 计量记录尚未进入执行证据的其它下游（付款、成本归集），本轮不扩展。
4. 前端只读展示，未新增计量编辑/审批入口，也未新增计量列表页。
5. 历史未关联 WBS 的计量记录不会出现在任何计划任务证据中，需要在后续业务中补录关联（本轮不提供批量回填）。

## 8. 数据库与授权边界

- 未新增或修改 ORM、业务表、索引、触发器、RLS。
- 未新增 Alembic migration，未执行 upgrade/downgrade。
- 未连接未经授权的业务数据库；CI 数据库用例为临时实例，不作为生产数据库验证结论。
- 未改变现有治理状态或历史数据库处置决定。
