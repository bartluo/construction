# P1-INTEGRATION-018 材料实际消耗与项目成本归集联动 实施报告

## 1. 基线与提交

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/bartluo/construction.git` |
| 分支 | `main` |
| 实施前远程 HEAD | `050f32567109212d6ec914ab0c86c441588d5012` |
| 功能提交 | `99837dfa74a4478f926ee58f576c7969413a1ab5` feat(integration): allocate verified material consumption to project costs |
| 报告提交 | `ceaad702d82cb3f39a0bae807d1f609665320114` docs(reports): add material consumption cost allocation report |

本阶段未重审、未回退 P1-INTEGRATION-001 至 017 的已验收范围；直接复用 016 的显式追溯链与 017 的入库来源分配记录作为数量依据。

## 2. 实施前的业务模型核对

| 模块 | 核对结论 | 本阶段处理 |
| --- | --- | --- |
| `cost.py` | 已有预算、成本科目（`DEFAULT_SUBJECTS`，材料费 `code=02`）、合同、实际支出 `Expense`、统计与预警；**没有任何材料成本 / 实际消耗成本归集能力** | 复用科目 `02` 与项目成本汇总口径（预算/合同/已确认支出仅作并列展示），不新建成本体系 |
| `materials.py` | 入库单明细 `DocumentLine` 只有数量，库存流水 `Movement` 只有方向与数量；**全模块没有任何价格字段** | 不作为单价来源 |
| `procurement.py` | 采购订单明细 `OrderLine` 有 `unit_price`（不含税，2 位小数）、`tax_rate`、`amount`（含税）；`LEDGER_RULE` 明确采购金额不等于实际成本 | 作为**唯一**可用单价来源，按不含税单价 + 税率换算含税金额 |
| `procurement_material_link.py` | 已有入库单 ↔ 验收/订单明细的显式关联记录 `LinkRecord` | 用于定位来源入库单对应的订单明细，不做同规格推断 |
| `site_log.py` | `MaterialUseRecord` 有 `material_id` / `used_quantity` / `unit` / `wbs_task_id`，无出库单与价格 | 登记使用数量口径 |
| `site_material_trace.py` / `inventory_source_allocation.py` | 016/017 已建立「使用记录 ↔ 出库流水」显式关联与「出库流水 ↔ 入库来源」显式分配，含有效/失效/未覆盖数量与原因 | 全部复用其只读追溯结果，不重复实现链路判定 |

结论：系统内不存在第二套成本系统，也没有可直接复用的材料实际成本归集功能，因此本阶段在既有成本科目与追溯链之上**扩展**一个归集记录仓储与查询服务。

## 3. 真实业务链路

```
施工日志（SiteLog）
  → 材料使用记录（MaterialUseRecord，used_quantity）
  → 显式关联的库存出库流水（UsageLinkRecord：usage_record_id + movement_id）
  → 显式来源分配（AllocationRecord：outbound_movement_id + inbound_movement_id）
  → 库存入库流水 → 材料入库单（Receipt）
  → 采购来源（LinkRecord → OrderLine.unit_price + tax_rate）
  → 材料实际成本归集记录（MaterialCostAllocationRecord，不可变快照）
  → 项目 / WBS / 材料分类 / 材料成本汇总
```

链路每一段都只由显式 ID 成立。未登记关联、未登记来源分配、来源失效、来源未覆盖的段落，全部如实标记为不可核实并单独展示，**不按材料名称、规格、供应商、数量或时间做任何推断**。

## 4. 数量口径

| 数量 | 含义 | 来源 |
| --- | --- | --- |
| `registered_quantity` | 施工日志登记使用数量 | `MaterialUseRecord.used_quantity` |
| `issued_quantity` | 与库存出库流水显式关联的数量 | `UsageLinkRecord.quantity` |
| `traceable_quantity` | 出库流水中状态有效（`active`、入库单未冲销、入库流水存在）的来源分配数量 | 016 追溯结果 |
| `verified_quantity` | **可核实来源数量** = min(已关联出库数量, 有效来源分配数量) | 计算 |
| `invalid_source_quantity` | 失效来源数量 | 016 追溯结果 |
| `uncovered_quantity` | 有效来源分配未覆盖的出库数量 | 016 追溯结果 |
| `uncovered_issue_quantity` | 已关联出库但**未登记任何来源分配**的数量 | 计算 |
| `registered_unlinked_quantity` | 登记使用数量中未建立任何出库关联的数量 | 计算 |
| `already_allocated_quantity` / `remaining_allocatable_quantity` | 已归集数量 / 剩余可归集数量（按来源分配分别扣减） | 归集记录按来源分配累计 |

- 只有 `verified_quantity` 允许进入归集；归集数量不得超过它（超出即 400/422 拒绝）。
- 失效来源、未覆盖数量、无出库关联的使用记录**不计入已归集成本**，在预览与汇总中单独展示。
- 数量统一 `Decimal`，保留 3 位小数、`ROUND_HALF_UP`（沿用 `materials.QUANTITY_UNIT`）。

## 5. 金额口径

- 单价来源唯一：**采购订单明细不含税单价** `OrderLine.unit_price` + `OrderLine.tax_rate`。
- 归集金额 = `unit_price × quantity × (1 + tax_rate / 100)`，每条归集记录独立舍入到分（2 位小数、`ROUND_HALF_UP`），与采购模块含税金额口径一致。
- 单价、税率、金额、价格来源说明与全部凭据 ID 随记录快照保存；后续采购订单变化不会静默改写历史归集金额。
- **无采购来源时不生成金额**：`amount_status = amount_unverifiable`，`preview_amount = null`，并给出原因（未登记采购关联 / 采购来源数据不可用 / 无入库来源分配），归集操作被拒绝。不使用 0 元、目录参考价或任何猜测值。
- 前端仅对后端返回的精确金额字符串做千分位展示，不在前端做累计运算。
- 汇总同时并列展示预算金额、合同金额、已确认支出金额，并明确标注与现场实际消耗成本**分属不同口径、不可相加**。

## 6. 业务操作与防重复

| 规则 | 实现 |
| --- | --- |
| 用户显式发起 | 仅 `POST /projects/{id}/material-costs/allocations` 写入，必须提交施工日志 ID + 使用记录 ID + 出库流水 ID + 来源分配 ID + `request_id`（FIX-02 后） |
| 幂等 | FIX-02 后幂等身份 = (`project_id`, `usage_record_id`, `movement_id`, `allocation_id`, `request_id`)；同一来源分配允许不同 `request_id` 分批归集；同一 `request_id` 重试返回既有记录并标记 `idempotent_replay=true`；参数（含请求数量/出库流水/来源分配）不同则拒绝 |
| 并发 | `request_id` 重放判定、剩余数量重算与追加在仓储 `RLock` 内原子完成；跨仓储读取（施工日志、材料、WBS、成本、追溯）全部在锁外取快照 |
| 不静默覆盖历史 | 记录无 update / delete 入口 |
| 更正机制 | 成本模块的 `correct_expense` 只作用于 `Expense`，不适用于新归集记录；无可靠冲销机制，因此**不提供历史金额改写入口** |
| 不自动生成 | 不创建付款、发票、结算申请或支付记录 |
| 失败无残留 | 校验与金额计算全部在追加之前完成，异常不写入任何记录 |

## 7. API 清单

前缀 `/api/v1/projects/{project_id}/material-costs`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `` | 项目材料实际消耗成本汇总（含按 WBS / 分类 / 材料维度、待核实行） |
| GET | `/detail` | 汇总 + 归集明细记录（明细金额之和等于汇总已归集金额） |
| GET | `/wbs/{wbs_task_id}` | WBS 任务材料实际消耗成本汇总 |
| GET | `/previews/{site_log_id}` | 施工日志全部使用记录的归集预览 |
| GET | `/previews/{site_log_id}/usages/{usage_record_id}` | 单条使用记录归集预览 |
| GET | `/allocations` | 归集记录列表 |
| POST | `/allocations` | 发起归集（幂等） |

全部查询只读，不修改施工日志、库存流水、入库单、出库单与来源分配记录。

## 8. 前端能力

`apps/web/src/app/(app)/cost/material-cost-panel.tsx` 集成在成本工作台「实际支出」之后：

- 项目级汇总卡片：已归集实际消耗成本、已核实可追溯数量、失效来源 / 未覆盖数量、待核实与不可归集数量、金额不可核实条数、待核实材料列表。
- 输入施工日志 ID 加载归集预览：使用记录级登记使用数量、关联出库数量、可核实来源数量、已归集数量、剩余可归集数量、失效来源数量、未覆盖数量、金额不可核实数量、未登记来源分配的出库数量、未关联出库的登记数量、剩余预估金额合计；来源分配级逐条展示来源分配 ID、出库流水 ID、入库流水 ID、入库单 ID、采购订单 ID、采购订单明细 ID、可核实数量、已归集数量、剩余可归集数量、单价 / 税率、预估金额、金额是否可核实及原因（FIX-01 后）。
- 状态徽标：已归集 / 可归集 / 不可归集 / 缺少来源分配；金额可核实 / 金额不可核实。
- 失效来源、未覆盖数量、单价缺失分别给出明确提示；金额不可核实或不可归集时**禁用归集按钮**。
- 二次确认后才提交；提交期间按钮禁用并显示「提交中…」，防止重复提交。
- 成功后展示归集结果（含操作 `request_id` 与幂等返回提示）并刷新汇总、剩余数量、归集明细与成本工作台数据（FIX-02 后）。
- 深链：施工日志、出库单、材料入库单、采购订单。
- 加载、空态、错误与重试；项目切换时清空旧项目数据，并丢弃迟到响应。
- 全部读写均通过 `api-client.ts` 的真实 HTTP 客户端完成。

## 9. 新增与修改文件

| 文件 | 类型 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | 新增：计价器、归集仓储、预览与汇总服务 |
| `apps/api/app/api/material_cost_allocation.py` | 新增：路由 |
| `apps/api/app/main.py` | 修改：装配 `MaterialCostPricer` / 归集仓储 / 服务与路由 |
| `apps/api/tests/test_material_cost_allocation.py` | 新增：18 类业务规则测试 |
| `apps/web/src/lib/api-client.ts` | 修改：材料成本归集类型与 6 个客户端函数 |
| `apps/web/src/app/(app)/cost/material-cost-panel.tsx` | 新增：归集面板 |
| `apps/web/src/app/(app)/cost/cost-workspace.tsx` | 修改：挂载面板 |
| `apps/web/tests/components/material-cost-panel.test.tsx` | 新增：面板 7 项交互测试 |
| `apps/web/tests/components/cost-workspace.test.tsx` | 修改：补充新接口 mock |
| `docs/reports/P1_INTEGRATION_018_REPORT.md` | 新增：本报告 |

## 10. 测试实际执行结果

### 10.1 后端专项（`tests/test_material_cost_allocation.py`，真实 `TestClient` + InMemory 仓储）

| 要求场景 | 测试 |
| --- | --- |
| 有效完整来源可预览成本 | `test_full_source_preview_has_verified_quantity_and_amount` |
| 有效完整来源可成功归集 | `test_full_source_can_be_allocated` |
| 无出库关联不能归集 | `test_usage_without_issue_link_cannot_be_allocated` |
| 失效来源不计入归集数量 | `test_invalid_source_is_not_counted_as_verified` |
| 有效与失效混合只归集有效数量 | `test_mixed_valid_and_invalid_sources_only_valid_quantity` |
| 未覆盖数量不能计入归集 | `test_uncovered_quantity_not_counted` |
| 价格来源缺失不生成虚假金额 | `test_missing_price_source_produces_no_amount` |
| 采购来源存在时价格来源正确展示 | `test_procurement_source_price_is_displayed` |
| 不同价格来源不混用 | `test_price_sources_are_not_mixed` |
| 重复归集幂等返回 | `test_duplicate_allocation_is_idempotent` |
| 并发归集不重复入账 | `test_concurrent_allocation_posts_once` |
| 跨项目记录不能归集 | `test_cross_project_usage_cannot_be_allocated` |
| WBS 汇总只含有效归集 | `test_wbs_summary_only_contains_valid_allocations` |
| 项目汇总与明细金额一致 | `test_project_summary_matches_detail` |
| Decimal 精度与 `ROUND_HALF_UP` | `test_decimal_precision_and_rounding` |
| 失败不留部分记录 | `test_failed_allocation_leaves_no_partial_record` |
| 查询不修改上游数据 | `test_queries_do_not_mutate_upstream` |
| 项目切换不显示旧项目数据 | `test_switch_does_not_show_old_records` |

结果：**18 passed**。

### 10.2 前端（`tests/components/material-cost-panel.test.tsx`）

归集预览（含深链）、归集成功并刷新、重复提交保护、失效来源与未覆盖数量提示、单价缺失提示、项目切换清空、加载 / 空态 / 错误 / 重试，结果：**7 passed**；`cost-workspace.test.tsx` 回归：**19 passed**。

### 10.3 全量

| 范围 | 结果 |
| --- | --- |
| 后端全量（排除依赖本地 PostgreSQL/Redis 的 `test_b1_database.py`、`test_infra_connections.py`、`test_health.py`） | 976 passed，0 failed |
| 后端全量（含上述环境依赖用例，本机无 PG/Redis） | 960 passed，17 failed（全部为数据库/Redis 连接不可用，与本次改动无关） |
| 前端全量 Vitest | 33 files / 456 tests passed |

### 10.4 静态检查

| 项 | 结果 |
| --- | --- |
| Ruff（`app`、`tests`） | 通过 |
| Mypy | 与基线一致（实施前 `050f325` 与实施后均为 209 条既有报错，检查文件 107 → 110；新模块 0 报错） |
| ESLint | 通过 |
| TypeScript（`tsc --noEmit`） | 通过 |
| Next.js production build | 通过（首次因残留 `.next/standalone` 目录 EPERM 失败，清理后构建成功） |

## 11. CI

| 项 | 结果 |
| --- | --- |
| 功能提交 | `99837dfa74a4478f926ee58f576c7969413a1ab5` |
| backend-ci Run ID | `51344977655`（success） |
| backend-ci · api-test | success（Ruff、Mypy、Pytest） |
| backend-ci · worker-test | success |
| backend-ci · compose-validate | success |
| frontend-ci Run ID | `51344977601`（success） |
| frontend-ci · web-check | success（ESLint、TypeScript、Vitest、Next.js production build） |

### 11.1 结论

初版功能提交 `99837df` 在两个流水线均通过，无失败 job。报告提交 `ceaad70` 仅修改文档，未触发 CI 工作流，因此其上一次功能提交 `99837df` 的 Run ID 即为初版代码证据（此前报告未区分两者，本次已修正）。

## 12. 数据库与治理边界

- 继续使用 **InMemory Repository**，归集记录仅保存在进程内存，重启即丢失。
- 未新增 ORM、未新增 Alembic migration、未新增业务表或字段。
- 未执行业务数据库 DDL/DML，未连接本地/共享/生产业务库执行写操作。
- 未修改 GD-06、GD-07、G0、B1/B2/B3 治理状态。
- 未执行任何真实付款或银行操作；未创建付款、发票、结算申请或支付记录。
- 未修改既有成本合同、采购订单、入库单、出库单、施工日志、WBS 记录；归集查询与预览不写上游数据（有测试覆盖）。

## 13. 尚未解决的问题

1. **价格来源单一**：系统内除采购订单明细单价外没有材料计价规则（入库单明细、库存流水、材料档案均无价格）。无采购来源的使用记录只能保持「数量可追溯、金额不可核实」。
2. **归集不可更正**：现有成本冲销/更正只作用于 `Expense`，不适用于新归集记录；本阶段不提供改写入口，错误归集目前无法在系统内作废。
3. **一个来源分配对应一条记录**：FIX-01 已修复，见第 14 节；同一出库流水下每条有效来源分配现在独立计价并形成一条不可变归集明细。
4. **WBS 汇总口径**：仅统计使用记录登记了 WBS 任务的部分，未登记 WBS 的使用记录只进入项目级汇总。
5. **权限模型**：与 016/017 一致，沿用当前无鉴权边界。

## 14. FIX-01：多出库流水、多采购价格来源的成本归集准确性修复

负责人决定 P1-INTEGRATION-018 暂不验收，本轮仅修复计价与幂等粒度问题，不重审或重做 P1-INTEGRATION-001 至 017。

### 14.1 缺陷与修复

| 项 | 修复前 | FIX-01 |
| --- | --- | --- |
| 计价绑定 | `MaterialCostPricer.price(project_id, usage)` 遍历整条 `UsageTrace`，取第一条有效来源价格套用全部数量 | `price(project_id, usage, movement_id)` 仅取指定 `movement_id` 的 `UsageLinkTrace` 及其来源分配 |
| 多来源计价 | 同一出库流水多来源统一乘第一条来源单价 | 逐条 `AllocationSourceTrace` 独立核验入库凭据、采购关联、订单明细，独立计算数量、单价、税率与含税金额，最后按金额汇总；不平均、不套用 |
| 归集粒度 | 一次归集生成一条记录，幂等键 (`usage_record_id`, `movement_id`) | 入参新增必填 `allocation_id`；一条来源分配对应一条不可变归集明细，含 `inbound_movement_id`、`allocation_id`、`order_line_id` 等唯一回溯字段；幂等键 = (`usage_record_id`, `movement_id`, `allocation_id`) |
| 预览与汇总 | 使用记录级单一价格字段，按整条 usage 计价 | 预览与写入共享同一来源拆分与计价规则；`SourceLine` 展示 13 项明细字段（来源分配/出库流水/入库流水/入库单/采购订单/订单明细 ID、可核实数量、已归集数量、剩余可归集数量、单价、税率、预估金额、金额可核实性及原因）；有效数量与金额可核实数量分开呈现；项目/WBS 汇总只累计真实归集记录 |
| 不可核实金额 | 无可靠价格时可能以 0 元混入 | 无可靠价格来源单独标记 `amount_unverifiable` 并给出原因，拒绝归集金额，不生成虚假金额 |
| 幂等与并发 | 同一出库流水只能归集一次 | 同一来源分配重复提交（含修改请求数量）返回既有记录；不同来源分配可分别归集；仓储 `RLock` 内原子判重与追加，并发不重复入账；累计数量不超过来源有效数量；失败校验全部在追加前，不留部分记录 |

### 14.2 提交与 CI 证据（均为实际产生）

| 项 | 值 |
| --- | --- |
| 修复前基线 | `ceaad702d82cb3f39a0bae807d1f609665320114`（报告提交） |
| FIX-01 功能提交 | `7ecc9bec037d8f7fb2566d36de050be36b86957b` `fix(integration): price material cost by explicit source allocation` |
| FIX-01 报告提交 | `docs(reports): record material cost source pricing fix`（本报告所在提交；自引用 SHA 不预填） |
| backend-ci Run ID | `51361878255`（success：api-test / worker-test / compose-validate 全部 success） |
| frontend-ci Run ID | `51361877809`（success：web-check success） |

CI 证据对应 FIX-01 功能提交 `7ecc9be`；本报告为纯文档提交，不触发路径过滤后的 CI 工作流。

### 14.3 测试实际执行结果

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| 材料成本归集专项 | `pytest tests/test_material_cost_fix01.py tests/test_material_cost_allocation.py` | **38 passed**（原 18 项 + FIX-01 新增 20 项，覆盖要求 1–20 全部场景） |
| 后端全量 | `pytest` | **1017 passed，0 failed**（本轮未排除任何环境依赖测试；`conftest.py` 仅注入默认环境变量，全量通过 InMemory 仓储与 TestClient 执行，未连接业务数据库写操作；其中 1 项 `test_document.py` 为既有条件跳过） |
| 前端全量 | `vitest run --no-file-parallelism` | **33 files / 459 tests passed**（含面板 10 项组件测试；并行执行时既有 `changes-workspace` / `settlements-workspace` 测试存在偶发加载态抖动，串行执行全绿） |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 65 source files |
| ESLint | `eslint .` | 通过（0 error） |
| TypeScript | `tsc --noEmit` | 通过 |
| Next.js production build | `next build` | 通过 |

### 14.4 新增与修改文件（FIX-01）

| 文件 | 类型 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | 修改：指定出库流水计价、逐来源拆分计价、来源级幂等、预览与汇总统一口径 |
| `apps/api/app/api/material_cost_allocation.py` | 修改：路由说明同步来源分配粒度 |
| `apps/api/tests/test_material_cost_allocation.py` | 修改：原 18 项适配 `allocation_id` 与来源拆分预览 |
| `apps/api/tests/test_material_cost_fix01.py` | 新增：20 项 FIX-01 专项测试 |
| `apps/web/src/lib/api-client.ts` | 修改：来源拆分字段、归集入参 `allocation_id`、汇总字段 |
| `apps/web/src/app/(app)/cost/material-cost-panel.tsx` | 修改：来源拆分预览、逐来源归集与二次确认、成功刷新、异常提示 |
| `apps/web/tests/components/material-cost-panel.test.tsx` | 修改：10 项组件测试 |
| `apps/web/tests/components/cost-workspace.test.tsx` | 修改：汇总 mock 字段同步 |

### 14.5 治理边界与结论

继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务表或字段；未连接本地/共享/生产业务库执行写操作；未修改 GD-06、GD-07、G0、B1/B2/B3 治理状态；未创建付款、发票、结算申请或支付记录；未修改 P1-INTEGRATION-001 至 017 已验收功能；未删除历史归集记录或静默改写已有金额。

FIX-01 功能提交与报告提交均区分记录，CI 与测试证据真实可追溯；未启动数据库实施。

## 15. FIX-02：部分归集、操作幂等与剩余数量闭环

FIX-01 的多出库流水、多采购价格来源计价已通过 CI；本轮仅修复部分归集的操作幂等与剩余数量闭环，不重做 FIX-01，不重审 P1-INTEGRATION-001 至 017。

### 15.1 缺陷与幂等模型

同一来源分配首次只归集部分数量后，预览正确显示剩余数量；再次提交时因 FIX-01 幂等键 (`usage_record_id`, `movement_id`, `allocation_id`) 命中既有记录，直接返回历史记录而无法继续归集剩余数量。

FIX-02 调整为「来源分配下允许多个归集操作，每个操作独立幂等」：

| 规则 | 实现 |
| --- | --- |
| 幂等身份 | (`project_id`, `usage_record_id`, `movement_id`, `allocation_id`, `request_id`)；入参新增必填 `request_id`，记录保留 `request_id` 与 `requested_quantity` 供审计 |
| 请求重放 | 仓储按 `project_id` + `request_id` 保存完整请求指纹（施工日志、使用记录、出库流水、来源分配、请求数量、备注）；同 `request_id` 同参数重试返回既有记录并标记 `idempotent_replay=true`；任一参数不同则拒绝，不伪装成幂等重试 |
| 分批归集 | 同一来源分配允许不同 `request_id` 分多次归集，每次生成独立不可变明细，保存来源分配 ID、采购订单明细 ID、单价、税率、数量与金额，每条明细独立按 Decimal ROUND_HALF_UP 计算 |
| 剩余数量 | 来源有效数量 − 该来源已归集数量；锁内重算剩余数量，请求数量须 > 0 且 ≤ 剩余数量；累计绝不超过来源有效数量 |
| 并发原子性 | `RLock` 内完成 `request_id` 判重、剩余数量重算、校验与追加；同 `request_id` 并发仅生成一条记录，不同 `request_id` 并发不能使累计数量超限 |
| 历史与汇总 | 归集记录不可修改或删除；项目汇总、WBS 汇总、材料分类与材料汇总累计全部有效明细，预览来源行展示该来源历史归集明细及操作 `request_id`，明细金额之和等于汇总金额 |
| 只读与价格约束 | 预览与查询只读；无可靠采购价格的来源仍标记 `amount_unverifiable` 且拒绝归集金额；跨项目来源与 `request_id` 不串用 |

### 15.2 前端 request_id 生命周期

- 每次用户明确发起新归集（打开二次确认）时生成新的 `request_id`，并提交当前剩余数量 `quantity`。
- 请求超时或网络失败后保留同一确认与 `request_id`，点击「重试（复用原请求）」复用原请求身份；取消后重新发起才生成新的 `request_id`。
- 提交期间禁用重复点击；成功后刷新来源剩余数量、历史归集明细、项目汇总，并派发 `material-cost-allocations-updated` 事件刷新成本工作台与 WBS 汇总。
- 项目切换清空旧项目预览、确认状态与 `request_id`，并丢弃迟到响应；失败提示明确说明「提交未成功」且不会误报归集成功。
- 保留 FIX-01 的来源拆分、13 项明细字段、采购订单/入库单深链与金额不可核实提示。

### 15.3 提交与 CI 证据（均为实际产生）

| 项 | 值 |
| --- | --- |
| 修复前基线 | `bc5199a63d2f962ab82fce69e2a61a66f915c4f5`（FIX-01 报告提交） |
| FIX-01 功能提交 | `7ecc9bec037d8f7fb2566d36de050be36b86957b` |
| FIX-02 功能提交 | `94786ee4cdf583f2956e831111fa4a73a35e22cf` `fix(integration): support idempotent partial material cost allocations` |
| FIX-02 报告提交 | `docs(reports): record material cost partial allocation fix`（本报告所在提交；自引用 SHA 不预填） |
| backend-ci Run ID | `51373745893`（success：api-test / worker-test / compose-validate 全部 success） |
| frontend-ci Run ID | `51373745296`（success：web-check success） |

CI 证据对应 FIX-02 功能提交 `94786ee`；本报告为纯文档提交，不触发路径过滤后的 CI 工作流。

### 15.4 测试实际执行结果

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| FIX-02 专项 | `pytest tests/test_material_cost_fix02.py` | **19 passed**（覆盖要求 1–19） |
| P1-INTEGRATION-018 全部专项 | `pytest tests/test_material_cost_fix02.py tests/test_material_cost_fix01.py tests/test_material_cost_allocation.py` | **57 passed**（FIX-02 19 + FIX-01 20 + 初版 18，FIX-01 多价格来源测试全部继续通过） |
| 后端全量 | `pytest` | **1036 passed，0 failed**（未排除任何环境依赖测试；全量以 InMemory 仓储与 TestClient 执行，未连接业务数据库写操作；含既有条件跳过） |
| 前端全量 | `vitest run --no-file-parallelism` | **33 files / 462 tests passed**（含面板 13 项组件测试，覆盖要求 20–22；并行执行时既有工作台测试存在偶发加载态抖动，串行执行全绿） |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 65 source files |
| ESLint | `eslint .` | 通过（0 error） |
| TypeScript | `tsc --noEmit` | 通过 |
| Next.js production build | `next build` | 通过 |

### 15.5 FIX-02 新增与修改文件

| 文件 | 类型 |
| --- | --- |
| `apps/api/app/modules/material_cost_allocation.py` | 修改：`request_id` 操作级幂等与请求指纹、分批归集、锁内重算剩余数量、来源行历史明细 |
| `apps/api/app/api/material_cost_allocation.py` | 修改：路由说明同步操作级幂等 |
| `apps/api/tests/test_material_cost_fix02.py` | 新增：19 项 FIX-02 专项测试 |
| `apps/api/tests/test_material_cost_fix01.py` | 修改：补充 `request_id` 与 `requested_quantity` 断言 |
| `apps/api/tests/test_material_cost_allocation.py` | 修改：原 18 项适配 `request_id` |
| `apps/web/src/lib/api-client.ts` | 修改：`request_id` / `requested_quantity` / 来源历史明细类型 |
| `apps/web/src/app/(app)/cost/material-cost-panel.tsx` | 修改：`request_id` 生命周期、失败重试复用、历史明细展示、成功后刷新与事件 |
| `apps/web/src/app/(app)/cost/cost-workspace.tsx` | 修改：监听归集成功事件刷新成本工作台与 WBS 汇总 |
| `apps/web/tests/components/material-cost-panel.test.tsx` | 修改：13 项组件测试（含超时重试复用、新操作生成新 ID、成功刷新、项目切换隔离） |

### 15.6 治理边界与结论

继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务表或字段；未连接本地/共享/生产业务库执行写操作；未修改 GD-06、GD-07、G0、B1/B2/B3 治理状态；未修改 P1-INTEGRATION-001 至 017 已验收功能；未自动创建付款、发票、结算申请或支付记录；未删除或改写既有历史归集记录。

FIX-02 功能提交与报告提交分开记录，CI 与测试证据真实可追溯；未启动数据库实施。
