# P1-INTEGRATION-044 FIX-01：修复同任务重复归集的幂等重放

## 一、问题现象

一笔支出已归集到 WBS 任务 A 后，用**新的** `request_id` 提交相同支出、相同任务 A：

- 第一次请求返回 201 成功；
- 用同一个新 `request_id` 重试，返回 422「request_id 对应的归集记录不可用」。

## 二、问题原因

原实现把「请求幂等映射」和「归集历史」混在一起：

1. 归集历史记录 `SubcontractWbsAllocationRecord.request_id` 保存的是**创建该记录时**的 `request_id`；
2. 同任务重复提交分支（`allocate()` 第 208-215 行）只写入 `_request_fingerprints[request_id] = 指纹`，**没有**建立该 `request_id` 与已存在归集记录之间的映射；
3. `_replay_if_matching()` 命中指纹后，用 `record.request_id == data.request_id` 在历史里找记录。新 `request_id` 从未被任何记录持有，因此找不到，抛 422。

即：映射登记了「这个请求被接受过」，但没有登记「这个请求对应哪条记录」，导致重放不可用。

## 三、修复方案

明确区分两个结构（均在 `InMemorySubcontractWbsAllocationRepository` 内、同一 `RLock` 临界区中读写）：

| 结构 | 内容 | 用途 |
| --- | --- | --- |
| `_request_fingerprints` | `project_id → request_id → (参数指纹, 归集记录 ID)` | 请求幂等映射：校验参数一致性并定位可重放记录 |
| `_records` | 归集历史（`allocate` / `reallocate` 产生的业务记录） | 业务事实与可追溯历史 |

具体改动：

1. 新增 `_bind_request(project_id, data, record_id)`：统一登记 `request_id → (指纹, 记录 ID)`；新建记录与「同任务重复提交」两条路径都通过它登记。
2. `_replay_if_matching()` 按映射中的**记录 ID** 查找记录，不再依赖 `record.request_id`。因此：
   - 每个被接受的 `request_id` 都能稳定映射到其当初接受的归集记录；
   - 更换归属后，旧 `request_id` 重放返回原历史记录（`superseded=true`），**不会**把旧归属重新激活；
   - 同 `request_id` 参数不同仍抛 422 拒绝（先比对指纹）。
3. 同一支出同一任务重复提交仍只返回既有有效记录，**不新增历史**；一笔支出最多一条有效归集记录（`_active()` 与 `superseded` 机制未变）。
4. 唯一性判断、记录追加、历史标记与映射登记仍在同一 `RLock` 临界区内完成，锁顺序不变（归集锁 → 成本锁 → WBS 锁）。
5. API 契约、响应模型、状态码、错误文案均未变化。

## 四、新增回归测试

`apps/api/tests/test_actual_cost_subcontract_wbs_044.py`（真实 `create_app()` + `TestClient`）：

| 用例 | 覆盖要求 |
| --- | --- |
| `test_fix01_same_task_new_request_ids_replay` | 1 首次归集 A 成功；2 不同 `request_id` 重复提交返回原记录且历史仅 1 条；3 第二个 `request_id` 重放仍成功返回原记录；4 相同 `request_id` 相同参数重放成功；5 相同 `request_id` 不同参数 422 拒绝；并校验节点金额 800.00、计数 1（未重复累计） |
| `test_fix01_old_request_id_not_reactivated_after_reallocate` | 6 归集 A→B 后旧 `request_id` 重放只返回原历史记录（`superseded=true`、`superseded_by_record_id` 指向新记录），任务 A 金额 0.00、任务 B 3000.00、守恒成立；7 新 `request_id` 重放返回任务 B 当前记录且未取代；历史 2 条 |
| `test_fix01_concurrent_requests_all_replayable` | 8 10 线程并发、10 个不同 `request_id`：全部 201、同一记录 ID、历史仅 1 条且有效记录唯一；随后 10 个 `request_id` 逐一重放均 `idempotent_replay=true`；节点金额 5000.00、计数 1 |

原有测试未删除、未弱化；原有 `test_repeated_request_idempotent`（含「不同 `request_id` 重复提交」与「同 `request_id` 参数不同拒绝」断言）继续通过。

## 五、实际测试结果

| 命令 | 结果 |
| --- | --- |
| `pytest tests/test_actual_cost_subcontract_wbs_044.py tests/test_actual_cost_subcontract_043.py -q` | **43 passed**（044 25 项，含 FIX-01 新增 3 项；043 18 项） |
| `pytest tests/test_subcontract_cost_snapshot_041.py tests/test_subcontract_cost_integration_041.py tests/test_subcontract_cost_lifecycle_042.py tests/test_actual_cost_subcontract_043.py tests/test_actual_cost_subcontract_wbs_044.py tests/test_actual_cost_tree.py tests/test_actual_cost_trend.py tests/test_actual_cost_monthly_details.py tests/test_actual_cost_alerts.py tests/test_cost.py tests/test_wbs.py -q` | **293 passed** |
| 后端全量（忽略 `test_b1_database.py`、`test_infra_connections.py`，取消 `test_readiness_checks_real_dependencies`） | **1517 passed, 1 deselected** |
| `ruff check app tests` | All checks passed |
| `ruff format --check app/modules/subcontract_wbs_allocation.py tests/test_actual_cost_subcontract_wbs_044.py` | 均 already formatted |
| `mypy app` | Success: no issues found in 76 source files |

前端未修改，沿用 044 既有前端结果：`frontend-ci` 52105824175（web-check success）、44 files / 778 tests、ESLint、tsc、Next build 均通过。

## 六、CI

| 工作流 | Run ID | 提交 | Job 结果 |
| --- | --- | --- | --- |
| backend-ci | 52118037551 | `9ff61a6` | api-test success / worker-test success / compose-validate success |
| frontend-ci | 52105824175 | `59c8a47` | web-check success（本轮未改前端，沿用） |

功能提交：`9ff61a6` `fix(actual-cost): preserve subcontract allocation idempotent replays`

> 提交与 CI 通过只表示代码与自动化测试通过，**不代表**任何数据库授权、迁移许可或生产环境可用性。

## 七、边界

- 仍为 InMemory Repository，未连接业务 PostgreSQL，未执行 DDL/DML/upgrade/downgrade，未新增 ORM/migration/表/索引/触发器/RLS。
- 未改变 B1/B2/B3 授权状态，未修改 041 付款转换规则、成本金额与确认流程、WBS 进度与施工日志。
- 幂等与并发保护仍只在单进程内有效，不宣称解决多实例并发。

## 八、遗留

1. 请求映射随进程存活，重启后丢失（与归集记录一致）。
2. 多实例部署需要数据库级唯一约束或分布式锁，本轮未实现。
3. 不支持显式「取消归集、恢复为待归集」，本轮未扩大范围。
