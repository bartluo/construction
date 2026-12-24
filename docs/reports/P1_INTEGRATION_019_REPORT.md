# P1-INTEGRATION-019 材料实际消耗成本归集冲正闭环报告

## 1. 基线与提交

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/bartluo/construction.git` |
| 分支 | `main` |
| 实施前远程 HEAD | `8a9243e1310179916584b292b6bdb122636658dc` docs(reports): record material cost partial allocation fix |
| 功能提交 | `a41c10a6ae9ee4da02d845b20dd4a45d6c4f258e` feat(integration): add immutable material cost allocation reversals |
| 报告提交 | `459690a5e675f90a09251da14af42da432d3cd66` docs(reports): record material cost allocation reversal closure |
| FIX-01 修复提交 | `3fac593d41d55f7eeb1597ffe5b3bd561e96b8c0` fix(integration): use cumulative rounding for split material cost reversals |

本阶段未重审、未回退 P1-INTEGRATION-001 至 018 的已验收范围；直接复用 016 使用记录 ↔ 出库流水显式关联、017 出库 ↔ 入库来源分配记录、018 逐来源计价与 `request_id` 操作级幂等归集。

## 2. 实施前读取的文件

| 文件 | 用途 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | 归集模型、InMemory 仓储、计价器与预览/汇总服务 |
| `apps/api/app/api/material_cost_allocation.py` | 既有材料成本 API 前缀与路由 |
| `apps/api/tests/test_material_cost_fix02.py` | FIX-02 幂等与分批归集专项测试结构 |
| `apps/web/src/lib/api-client.ts` | 前端材料成本类型与 API 函数 |
| `apps/web/src/app/(app)/cost/material-cost-panel.tsx` | 材料成本面板组件 |
| `apps/web/tests/components/material-cost-panel.test.tsx` | 面板组件测试 |
| `docs/reports/P1_INTEGRATION_018_REPORT.md` | 018 基线与报告结构 |

## 3. 核心业务模型

新增**不可变冲正记录** `MaterialCostReversalRecord`，只追加、不修改原归集记录、不删除历史记录：

| 字段 | 说明 |
| --- | --- |
| `id` | 冲正记录 ID |
| `project_id` | 所属项目 |
| `original_allocation_id` | 被冲正的原归集记录 ID（必须真实存在） |
| `usage_record_id` / `movement_id` / `allocation_id` | 原归集追溯键 |
| `request_id` | 幂等操作 ID |
| `quantity` | 冲正数量（正数） |
| `amount` | 冲减金额（正数，汇总时从原归集金额中扣除） |
| `reason` | 冲正原因（必填，1–500 字符） |
| `created_at` | 创建时间 |
| `unit_price` / `tax_rate` / `price_source` | 复制原记录价格来源 |
| `order_id` / `order_code` / `order_line_id` | 复制原记录采购订单明细追溯 |
| `procurement_receipt_id` / `receipt_id` / `inbound_movement_id` | 复制原记录入库追溯 |
| 材料与 WBS 字段 | 复制原记录材料编码/名称、分类、WBS 任务 |

冲正金额以正数保存并标识为**成本冲减**，项目汇总、WBS 汇总、材料分类与材料汇总统一按净额计算：

```
实际材料成本 = 原归集金额合计 − 冲正金额合计
实际归集数量 = 原归集数量合计 − 冲正数量合计
```

## 4. 冲正业务规则

1. 冲正数量必须大于 0（`Decimal` 3 位量化，`ROUND_HALF_UP`）。
2. 冲正数量不得超过原归集记录尚未冲正的数量。
3. 冲正金额采用**累计数量舍入差额法**（FIX-01 修正）：在 `RLock` 临界区内计算
   `target_amount = tax_inclusive_amount(累计冲正数量, 原单价, 原税率)`，
   本次金额 = `target_amount − 已冲正金额`，2 位 `ROUND_HALF_UP`，与 018 计价函数完全一致。
   校验本次金额 ≥ 0、累计冲减金额 ≤ 原归集金额、剩余金额 ≥ 0。本次金额允许为 `0.00`（合法的累计舍入结果）。
4. 冲正金额在业务记录中以正数保存，汇总时扣除。
5. 同一原记录允许分多次冲正，累计数量不得超过原记录归集数量。
6. 已全部冲正的原记录再次冲正返回 422。
7. 冲正记录保留原记录价格来源、采购订单明细 ID、来源分配 ID 等全部追溯信息。
8. 跨项目冲正返回 404（原记录在目标项目不存在）。
9. 不提供任何修改或删除冲正记录/原归集记录的接口。
10. 冲正记录必须引用真实存在的原归集记录，禁止凭空冲正。

## 5. 幂等与并发实现

- 幂等身份：`project_id + original_allocation_id + request_id`。
- 请求指纹：`(original_allocation_id, _quantize_quantity(quantity), reason)`，按 `project_id + request_id` 保存。
- 同一 `request_id`：
  - 指纹完全一致：返回既有冲正记录，`idempotent_replay=true`；
  - 原记录、数量或原因任一不同：`BusinessRuleError` → HTTP 422，不写入任何记录。
- 不同 `request_id` 可对同一原归集记录分批冲正。
- 幂等判定、已冲正数量重算、剩余可冲正数量校验与记录追加全部在同一 `RLock` 临界区内完成，失败不留下部分冲正记录。
- 并发不同 `request_id`：累计冲正数量不会超过原记录数量；并发相同 `request_id`：只生成一条冲正记录。

## 6. 净额口径与来源预览

- 来源分配预览 `already_allocated_quantity` = 原归集数量 − 已冲正数量；
- `remaining_quantity` = 有效来源数量 − 当前净归集数量；
- 冲正释放的数量可以重新归集，但重新归集时剩余数量同样按净额计算，不突破来源有效数量上限；
- 来源分配历史明细 `history` 逐条返回：原归集记录、每一条冲正记录、冲正原因、原归集数量与金额、已冲正数量与金额、剩余有效数量与金额，历史记录不做隐藏；
- 项目明细 `MaterialCostDetail.reversals` 返回项目全部冲正记录。

## 7. API 清单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/v1/projects/{project_id}/material-costs/reversals` | 追加冲正记录，201，返回 `{record, idempotent_replay}` |
| `GET` | `/api/v1/projects/{project_id}/material-costs/reversals` | 只读查询项目冲正记录 |
| `GET` | `/api/v1/projects/{project_id}/material-costs` | 项目汇总，新增 `reversed_amount` / `reversed_quantity` / `reversal_count` |
| `GET` | `/api/v1/projects/{project_id}/material-costs/detail` | 明细，新增 `reversals` |
| `GET` | `/api/v1/projects/{project_id}/material-costs/wbs/{wbs_task_id}` | WBS 汇总，新增冲正统计 |
| `GET` | `/api/v1/projects/{project_id}/material-costs/previews/{site_log_id}/usages/{usage_record_id}` | 使用预览，来源行新增 `reversed_quantity` / `reversed_amount` / `remaining_amount` / `history` |

既有 `GET/POST /allocations`、预览与汇总接口结构保持不变，仅扩展响应字段。

## 8. 前端实施

`material-cost-panel.tsx`：

1. 每条原归集明细展示原归集数量与金额、已冲正数量与成本冲减金额、剩余有效数量与金额，并逐条列出冲正记录与原因；
2. 每条原归集明细提供「冲正该归集记录」入口，需填写冲正数量（默认剩余可冲正数量）与必填冲正原因；
3. 提交前显示二次确认区，明确「冲正金额作为成本冲减，从已归集成本中扣除；原记录不会被修改或删除」；
4. 明确发起新冲正时生成新的 `request_id`；
5. 网络失败重试复用原 `request_id` 与冲正参数（「重试（复用原请求）」）；
6. 提交期间按钮禁用并显示「提交中…」，防止重复点击；
7. 成功后刷新项目汇总与归集预览，并派发 `material-cost-allocations-updated` 事件触发成本工作台刷新；
8. 项目切换清空冲正确认状态、错误与提示；
9. 汇总卡片展示成本冲减金额、冲正数量与冲正条数；
10. 已全部冲正的记录按钮显示「已全额冲正」并禁用；
11. 前端不做任何金额累计，全部使用后端返回的 Decimal 字符串。

## 9. 实际修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | 新增冲正模型/结果/历史行，仓储 `reverse`/`list_reversals`，净额汇总、预览释放数量与重新归集口径 |
| `apps/api/app/api/material_cost_allocation.py` | 新增 `POST/GET /reversals` |
| `apps/api/tests/test_material_cost_fix03.py` | 新增 22 项冲正专项后端测试 |
| `apps/web/src/lib/api-client.ts` | 新增冲正类型与 `createMaterialCostReversal` / `getMaterialCostReversals`，扩展现有类型 |
| `apps/web/src/app/(app)/cost/material-cost-panel.tsx` | 冲正入口、二次确认、request_id 生命周期、冲减展示与全冲正禁用 |
| `apps/web/tests/components/material-cost-panel.test.tsx` | 新增 5 项冲正组件测试（共 18 项） |
| `apps/web/tests/components/cost-workspace.test.tsx` | 汇总 fixture 补齐冲正字段 |

## 10. 测试与静态检查真实结果

| 项目 | 结果 |
| --- | --- |
| 019 后端专项 `test_material_cost_fix03.py`（含 FIX-01 新增 11 项） | 33 passed |
| 018 全部专项回归（`test_material_cost_allocation.py` + fix01 + fix02） | 57 passed |
| 后端全量测试 | 1069 passed |
| 前端全量测试（`vitest run --no-file-parallelism`） | 33 files / 467 passed |
| Ruff（`apps/api`） | All checks passed |
| Mypy（`apps/api` app） | Success: no issues found in 65 source files |
| ESLint（`apps/web`） | 通过，无告警输出 |
| TypeScript（`tsc --noEmit`） | 通过 |
| Next.js production build | 成功 |

## 11. GitHub Actions

| 提交 | 工作流 | Run ID | Job 结果 |
| --- | --- | --- | --- |
| `a41c10a` | backend-ci | 51551909998 | compose-validate success / api-test success / worker-test success |
| `a41c10a` | frontend-ci | 51551910042 | web-check success |
| `3fac593`（FIX-01） | backend-ci | 51560080618 | compose-validate success / api-test success / worker-test success |

FIX-01 仅修改 `apps/api/**`，按路径过滤不触发 frontend-ci，因此该提交无 frontend Run；前端最近一次真实运行即 `a41c10a` 上的 51551910042（success），FIX-01 后本地已重新执行前端全量测试、ESLint、TypeScript 与 production build 并全部通过。工作流按路径过滤（`apps/api/**`、`apps/worker/**`、`apps/web/**`），后续仅修改 `docs/reports/**` 的提交不会触发工作流。

## 12. 报告提交

| 项 | 值 |
| --- | --- |
| 报告提交 SHA（019 主体） | `459690a5e675f90a09251da14af42da432d3cd66` |
| FIX-01 修复提交 SHA | `3fac593d41d55f7eeb1597ffe5b3bd561e96b8c0` fix(integration): use cumulative rounding for split material cost reversals |

## 13. 数据库与治理边界

- 未新增 ORM 模型、Alembic migration、业务表或数据库字段；
- 未连接本地、共享或生产业务数据库执行任何写操作；
- 继续使用 InMemory Repository，冲正记录保存在 `InMemoryMaterialCostAllocationRepository` 内存结构中；
- 未修改施工日志、库存流水、入库单、出库单、来源分配记录，未创建付款、发票、结算或审批记录；
- GD-06、GD-07、G0、B1/B2/B3 治理状态保持不变；
- 未生成任何虚假的审批、授权、签名或验收记录。

## 14. 已知边界（本阶段不做）

- 冲正记录尚未持久化到数据库（需单独的数据持久化授权阶段）；
- 未实现冲正审批工作流，冲正由用户显式发起并记录操作 `request_id` 与原因；
- 未提供修改或删除冲正记录的入口，历史冲正记录不可修改。

## 15. FIX-01：分批冲正金额累计舍入超额修复

### 15.1 缺陷

同一原归集记录分多次冲正时，原实现每次按本次数量独立 `ROUND_HALF_UP` 舍入后直接累加。原归集数量 `1.000`、单价 `0.01`、税率 `0`、原金额 `0.01`，两次各冲正 `0.500` 时每次独立舍入均为 `0.01`，累计冲减 `0.02` 超过原归集金额，净成本变为负数。

### 15.2 修复算法（累计数量舍入差额法）

全部步骤在同一 `RLock` 临界区内完成：

1. 查询该原归集记录已冲正数量与已冲正金额；
2. 计算本次冲正后的累计冲正数量 `cumulative_quantity = 已冲正数量 + 本次数量`；
3. 计算累计目标金额 `target_amount = tax_inclusive_amount(cumulative_quantity, 原单价, 原税率)`；
4. 本次冲正金额 `amount = target_amount − 已冲正金额`；
5. 校验：本次数量 > 0、累计数量 ≤ 原归集数量、本次金额 ≥ 0、累计冲正金额 ≤ 原归集金额、剩余金额 ≥ 0；
6. 原子追加本次数量、金额、请求指纹与冲正记录。

同一 `request_id` 重试仍优先返回原冲正记录，不重新计算、不追加。本次金额允许为 `0.00`（合法的累计舍入差额），不拒绝该数量冲正，也不人为补足一分钱；冲正记录仍保留真实数量、原因与操作 ID。

### 15.3 修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | `reverse()` 改为累计数量舍入差额法并新增金额与剩余金额校验 |
| `apps/api/tests/test_material_cost_fix03.py` | 新增 11 项 FIX-01 金额边界专项（含 4 组参数化批次一致性） |

### 15.4 新增专项测试（均经真实 API / InMemory Repository 业务链路）

| 覆盖点 | 测试 |
| --- | --- |
| 0.01 元原归集分两次各冲 0.500，累计不超过 0.01；第二次金额为 0.00；剩余金额非负 | `test_split_reversal_cannot_exceed_original_amount` |
| 2 批 / 3 批 / 多批不等数量，累计金额等于同一累计数量一次性舍入结果 | `test_batches_match_single_cumulative_rounding`（4 组参数） |
| 含税单价分批冲正累计一致，项目/WBS/分类/材料汇总无负净额 | `test_taxed_split_reversal_matches_cumulative` |
| 并发不同 `request_id` 累计金额不超原金额 | `test_concurrent_reversals_amount_never_exceed` |
| 并发相同 `request_id` 只生成一条记录、金额不重复累计 | `test_concurrent_same_request_id_amount_not_double_counted` |
| 数量累计上限不受影响 | `test_cumulative_quantity_still_capped` |
| 全额分批冲正后项目/WBS/分类/材料汇总均无负净成本 | `test_summaries_never_negative_after_full_split` |
| 冲正释放数量与重新归集行为不受影响 | `test_released_quantity_and_reallocation_unaffected` |

### 15.5 回归与静态检查结果

| 项目 | 结果 |
| --- | --- |
| 019 全部后端专项（含 FIX-01 新增 11 项） | 33 passed |
| 018 全部 57 项专项回归 | 57 passed |
| 后端全量测试 | 1069 passed |
| 前端全量测试 | 33 files / 467 passed |
| Ruff / Mypy | All checks passed / no issues found in 65 source files |
| ESLint / TypeScript / Next.js production build | 通过 / 通过 / 成功 |

### 15.6 边界

未修改原归集记录，未删除或改写历史冲正记录；未新增 ORM、Alembic migration、数据库表或字段；未连接任何业务数据库；未修改已验收 001—018 模块业务逻辑；GD-06、GD-07、G0、B1/B2/B3 治理状态保持不变。
