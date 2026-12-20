# P1-INTEGRATION-017 库存出库与材料入库来源分配及采购来源闭环 实施报告

## 1. 基线与提交

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/bartluo/construction.git` |
| 分支 | `main` |
| 实施基线 | `c542198532fd5c21ea71eb23732a7c001bce2bb0`（P1-INTEGRATION-016 报告提交，`docs(reports): note report commit CI trigger scope`） |
| 功能提交 | `db465baaae9922f05e8216777b2b27ba64b851b8` feat(integration): allocate inventory issue sources to receipts |
| 报告提交 | 见第 8 节（`docs(reports): add inventory source allocation report`） |

本阶段未重审、未改动 P1-INTEGRATION-001 至 016 已关闭范围。016 的只读追溯能力被复用并扩展为「显式来源分配成立才展示入库单与采购来源」。

## 2. 闭环链路与实现范围

目标链：采购订单 → 到货批次 → 验收 → 材料入库单 → 库存入库流水 → 库存出库流水 → 施工日志物料使用记录 → WBS 任务。

016 的结论是「出库段与入库段之间没有显式关联字段」，因此不可追溯。本阶段**新增显式来源分配记录**补齐该段，并且只依据真实流水 ID 与分配记录建立关系。

| 链路段 | 是否可核实 | 依据 |
| --- | --- | --- |
| 施工日志 → 物料使用记录 | 可追溯 | 日志详情 `material_records` 真实记录 ID |
| 物料使用记录 → 库存出库流水 | 可追溯（需显式登记，016） | 使用记录 ID + 出库流水 ID |
| 库存出库流水 → 库存入库流水 | **可追溯（需显式来源分配，017）** | 分配记录的 `outbound_movement_id` / `inbound_movement_id` |
| 库存入库流水 → 材料入库单 | 可追溯 | 流水 `document_type=receipt`、`document_id` = 入库单 ID |
| 材料入库单 → 采购订单 / 到货批次 / 验收 | 可追溯 | 复用 015 `ProcurementMaterialLinkService.material_source` |
| 施工日志 / WBS / 项目汇总 | 可追溯（含不可核实计数） | 使用记录 → 关联 → 分配 → 入库单 → 采购链 |

关键约束：**不按材料名称、规格、供应商、数量、时间推断来源；数量相等不作为来源成立的依据**。分配只有在调用方提交两个真实流水 ID 时才成立；未登记分配或只分配了部分数量时，追溯结果明确标记为不可追溯并给出原因。

## 3. 来源分配业务规则

### 3.1 分配记录字段

`AllocationRecord`：`id, project_id, outbound_movement_id, outbound_document_type, outbound_document_id, outbound_document_code, inbound_movement_id, inbound_document_code, receipt_id, material_id, material_code, material_name, warehouse_id, warehouse_name, allocated_quantity, status, note, created_at`。

请求体 `AllocationInput`（`extra="forbid"`）：`outbound_movement_id, inbound_movement_id, allocated_quantity (> 0), note`。

`status` 取值：`active`（来源有效）/ `source_invalid`（来源失效）。

### 3.2 校验规则（按顺序，命中即拒绝）

| # | 规则 | 错误类型 / 原因常量 |
| --- | --- | --- |
| 1 | 出库流水必须真实存在且属于当前项目 | 404 `REASON_OUTBOUND_MISSING` |
| 2 | 出库流水方向必须为 `out` | 422 `REASON_OUTBOUND_DIRECTION` |
| 3 | 入库流水必须真实存在且属于当前项目 | 404 `REASON_INBOUND_MISSING` |
| 4 | 入库流水方向必须为 `in` | 422 `REASON_INBOUND_DIRECTION` |
| 5 | 出库流水 `document_type` 必须为 `issue` / `requisition` | 422 `REASON_OUTBOUND_TYPE` |
| 6 | 入库流水 `document_type` 必须为 `receipt` | 422 `REASON_INBOUND_TYPE` |
| 7 | 出库与入库流水必须属于同一项目、同一 `material_id` | 422 `REASON_MATERIAL_MISMATCH` |
| 8 | 入库流水必须能定位到真实材料入库单 | 422 `REASON_INBOUND_RECEIPT_MISSING` |
| 9 | 入库单不得已冲销（`reversal_id is not None`） | 422 `REASON_INBOUND_REVERSED` |
| 10 | 同一出库流水不得重复分配给同一入库流水 | 409 `REASON_DUPLICATE` |
| 11 | 同一出库流水累计分配量 ≤ 有效出库数量 | 422 `REASON_OUTBOUND_EXCEEDED` |
| 12 | 同一入库流水累计分配量 ≤ 有效可分配数量 | 422 `REASON_INBOUND_EXCEEDED` |
| 13 | 分配数量必须大于零 | 请求体校验 422 `REASON_QUANTITY_NON_POSITIVE` |

### 3.3 有效数量口径

- 出库有效量 = 该出库流水（`issue` / `requisition`）的 `quantity`；其余类型（`transfer`、`stocktake`、`return`、`receipt_reverse` 等）一律返回明确原因，不作为有效来源。
- 入库有效可分配量 = 入库流水（`receipt`）的 `quantity`；入库单冲销后该流水不再可分配，返回 `REASON_INBOUND_REVERSED`。
- 模型无法可靠计算冲销/退料后有效量的情形（例如退料未生成可核对的反向流水），统一返回上述明确原因，**不做任何假设性折算**。

### 3.4 并发与幂等

- 校验、累计量读取与写入在仓储 `RLock` 内完成，避免两个并发请求同时读到相同剩余量后超额分配。
- 专项测试用 `ThreadPoolExecutor` 发起 6 个并发相同请求：仅 1 个 `201`，其余 `409`，累计分配量未超过出库数量。
- 所有读取接口返回深拷贝（`model_copy(deep=True)`），调用方修改结果不影响仓储数据。

### 3.5 无副作用

- 分配只写本模块新增的 InMemory 仓储，不修改库存流水、入库单、出库单、施工日志、WBS。
- 查询接口全部只读；专项测试对比查询前后流水数量与库存数量完全一致。

## 4. API 清单

前缀 `/api/v1/projects/{project_id}/inventory-allocations`（全部限定同一 `project_id`）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `""` | 项目级可追溯统计（可分配出库数、全部/部分/未分配数、分配笔数、可追溯/失效数） |
| GET | `/outbounds/{movement_id}` | 按出库流水查询入库来源：出库流水、累计/剩余、已分配列表、可分配候选（含不可分配原因） |
| GET | `/inbounds/{movement_id}` | 按入库流水查询出库去向 |
| GET | `/receipts/{receipt_id}` | 按材料入库单查询出库去向汇总（反查该入库单全部入库流水） |
| GET | `/wbs/{wbs_task_id}` | 按 WBS 任务查询材料来源分配汇总 |
| GET | `/allocations` | 分配记录列表 |
| POST | `/allocations` | 登记来源分配（唯一写操作，201） |

施工日志完整来源链复用 016 接口：`GET /api/v1/projects/{project_id}/material-trace/site-logs/{site_log_id}`，其中每条使用记录的 `links[]` 新增 `allocated_quantity, unallocated_quantity, allocation_status, sources[]`；`sources[]` 给出分配 ID、入库流水、入库单、采购订单/批次/验收与可核实原因。

## 5. 前端操作入口

| 入口 | 位置 | 能力 |
| --- | --- | --- |
| 出库流水详情 → 入库来源分配 | `materials/document-sections.tsx` 流水详情（`direction=out` 时） | 展示出库数量、累计分配、剩余未分配、分配笔数与未分配/部分/全部状态；已分配列表（入库单深链、采购订单深链、批次与验收条数、冲销标记、失效原因）；选择真实入库流水候选并登记数量与备注 |
| 材料入库单详情 → 出库去向 | `materials/document-sections.tsx` 入库单详情「使用去向」面板 | 在 016 使用去向之外新增「出库去向（显式来源分配）」，列出分配到该入库单的出库流水并提供出库流水深链 |
| 施工日志 → 材料来源追溯 | `site-logs/sections.tsx` | 使用记录 → 出库流水 → 来源分配 → 入库单 → 采购订单/批次/验收；`allocation_status` 徽标（未分配/部分分配/全部分配/来源已失效）与不可核实原因 |
| 深链 | — | 入库单 `/materials?projectId=&receiptId=`；出库流水 `/materials?projectId=&movementId=`；采购订单 `/procurement?projectId=&orderId=`；施工日志 `/site-logs?projectId=&logId=` |

前端行为约束：

- 候选仅展示 `status="allocatable"` 的入库流水；不可分配项只显示计数与原因，不提供选择。
- 提交时按钮进入「提交中…」并禁用，防重复提交；422/409 错误直接展示后端消息与状态码。
- 项目切换后清除旧项目的入库单/流水深链，并丢弃迟到响应（`useTraceQuery` 的 `current` 标志）。

## 6. 新增与修改文件

新增：

- `apps/api/app/modules/inventory_source_allocation.py`：分配仓储、视图模型、`InventorySourceAllocationService`。
- `apps/api/app/api/inventory_source_allocation.py`：7 个路由。
- `apps/api/tests/test_inventory_source_allocation.py`：后端专项测试 30 项。
- `apps/web/tests/inventory-allocation-panel.test.tsx`：前端专项测试 19 项。

修改：

- `apps/api/app/main.py`：装配 `inventory_source_allocation_repository`、`inventory_source_allocation_service`，注册路由，并向 016 追溯服务注入分配仓储。
- `apps/api/app/modules/site_material_trace.py`：`UsageLinkTrace` 增加分配字段与 `sources`；出库类流水的追溯改由显式分配决定（`_issue_link_trace`、`_allocation_source_trace`、`_receipt_trace`、`_procurement_trace`）；本地 `AllocationRepositoryLike` Protocol 避免循环导入。
- `apps/web/src/lib/api-client.ts`：分配相关类型与 `getOutboundSources`、`getInboundDestinations`、`getReceiptAllocationSummary`、`getWbsAllocationSummary`、`getProjectAllocationSummary`、`createAllocation`。
- `apps/web/src/app/(app)/site-logs/material-trace-panel.tsx`：施工日志来源链展示、出库来源分配面板、入库单出库去向。
- `apps/web/src/app/(app)/materials/document-sections.tsx`：流水详情嵌入来源分配面板，入库单详情嵌入出库去向。
- `apps/web/src/app/(app)/materials/materials-workspace.tsx`：支持 `movementId` 深链并在项目切换时清除。
- `apps/web/tests/material-trace-panel.test.tsx`：适配新增字段与按 URL 分流的 fetch mock。

## 7. 测试实际执行结果

### 7.1 后端专项（`tests/test_inventory_source_allocation.py`）

30 项全部通过（要求 ≥ 25）。覆盖：单笔来源分配、一出多入、一入多出、不同物料拒绝、不同项目拒绝、不存在流水拒绝、错误方向拒绝、冲销入库单拒绝、调拨/退料等异常流水拒绝、出库流水类型错误拒绝、零/负数量拒绝、出库累计超额拒绝、入库累计超额拒绝、重复分配冲突、6 并发不超额、入库来源采购链查询、出库反向来源查询、入库单反向去向、施工日志完整追溯、WBS 汇总、项目级统计、未分配与部分分配状态、冲销后来源失效、查询无副作用、项目隔离、深拷贝与并发读取、不存在入库流水 404。

### 7.2 相关模块回归

`test_inventory_source_allocation.py`、`test_site_material_trace.py`、`test_procurement_material_link.py`、`test_materials.py`、`test_site_log.py`、`test_wbs.py`：**259 通过，0 失败，0 错误，0 跳过**。016 原 36 项追溯测试在语义更新后仍全部通过。

### 7.3 后端全量

命令：

```bash
python -m pytest tests -q --ignore=tests/test_b1_database.py --ignore=tests/test_infra_connections.py \
  --deselect tests/test_health.py::test_readiness_checks_real_dependencies
```

结果：**939 通过，0 失败，0 错误，0 跳过**。

明确排除项：

- `tests/test_b1_database.py`：需要真实数据库环境（GD-06/B1 治理范围），本阶段禁止连接业务库。
- `tests/test_infra_connections.py`：需要外部基础设施连通性。
- `tests/test_health.py::test_readiness_checks_real_dependencies`：探活真实外部依赖，需网络与外部服务。

### 7.4 静态检查

- `ruff check app tests`：All checks passed。
- `mypy app`：Success，63 个源文件无问题。

### 7.5 前端

- 专项 `tests/inventory-allocation-panel.test.tsx`：19 项通过（要求 ≥ 15）。覆盖来源分配列表、新增分配、剩余数量展示、超额提交错误、项目切换、异步迟到响应、出库详情来源展示、入库详情反向去向、施工日志完整来源链、采购订单深链、空/加载/错误状态、部分分配与全部分配状态、冲销状态、重复提交保护。
- 016 面板 `tests/material-trace-panel.test.tsx`：17 项通过。
- 前端全量 `vitest run`：**32 个文件 / 447 项全部通过**。
- `tsc --noEmit --incremental false`：通过。
- `eslint src tests`：通过。
- `next build`：production build 成功（`/materials`、`/site-logs`、`/procurement` 等页面正常产出）。

## 8. CI

| 项 | 结果 |
| --- | --- |
| 功能提交 | `db465baaae9922f05e8216777b2b27ba64b851b8` |
| backend-ci Run ID | `50601745961`（success） |
| backend-ci · api-test | success（Ruff、Mypy、Pytest 无数据库实施全部通过） |
| backend-ci · worker-test | success |
| backend-ci · compose-validate | success |
| frontend-ci Run ID | `50601745875`（success） |
| frontend-ci · web-check | success（ESLint、TypeScript、Vitest、Next.js production build） |

## 9. 数据库与治理边界声明

- 本阶段继续使用 **InMemory Repository**，分配数据仅保存在进程内存，服务重启即丢失。
- 未新增 ORM、未新增 Alembic migration、未新增业务表字段。
- 未执行业务数据库 DDL/DML，未连接本地/共享/生产业务库执行写操作，未 downgrade/删除/回滚任何历史数据库对象。
- 代码实现与 CI 通过不构成任何数据库实施授权；GD-06、GD-07、G0、B1/B2/B3 治理状态不因本阶段改变。
- 未修改库存流水、入库单、出库单、施工日志、WBS 的状态机与既有数据。

## 10. 尚未解决的问题

1. **分配不可撤销/更正**：本阶段只提供登记，未提供修改或撤销分配记录；错误分配目前只能通过新分配覆盖剩余量的方式处理，缺少作废入口。
2. **冲销后的存量分配**：入库单冲销后相关分配标记为 `source_invalid` 并可被查询，但系统不自动重新分配，需人工在出库详情重新登记来源。
3. **退料（return）有效量**：现有模型未生成可与入库流水一一核对的反向流水，退料后的可分配量无法可靠计算，统一按明确原因拒绝分配。
4. **WBS 汇总口径**：仅统计已关联到 WBS 任务的使用记录，未关联 WBS 的使用记录只进入项目级统计。
5. **权限模型**：与 016 一致，接口沿用当前无鉴权边界，未引入新的权限控制。

## 11. FIX-01：修复失效来源分配导致的错误完整追溯

### 11.1 问题

`site_material_trace.py` 的 `_issue_link_trace()` 用**全部分配记录**累计 `allocated`，并以 `allocated >= movement.quantity` 判定 `allocation_status="full"`；`valid` 只要求存在一条有效来源即 `traceable=True`。因此失效来源（入库单已冲销、入库流水不可用）的分配量被计入完整追溯数量：出库 10、有效 5、失效 5 时会被错误判定为「全部分配、完整可追溯」。

### 11.2 修复口径

数量口径（查询时计算，不改历史记录）：

| 字段 | 口径 |
| --- | --- |
| `total_allocated_quantity` | 已登记分配总量 = 有效量 + 失效量 |
| `valid_allocated_quantity` | 来源有效且可核实（分配 `active`、入库流水存在且入库单未冲销）的分配量之和 |
| `invalid_allocated_quantity` | 来源失效（`source_invalid`）的分配量之和，**不计入有效覆盖量** |
| `uncovered_quantity` | 出库流水数量 − 有效分配量；登记总量超过出库量时如实为负值，不掩盖异常 |
| `allocated_quantity` | 兼容保留，语义为有效分配量（= `valid_allocated_quantity`） |
| `unallocated_quantity` | 兼容保留，语义为未覆盖量（= `uncovered_quantity`） |

状态判定：

- 无任何有效来源 → `allocation_status="invalid"`，原因「入库来源已失效」。
- 有效量 > 0、有效量覆盖全部出库量、**且不存在失效来源** → `full` 且 `traceable=True`。
- 其余情况（部分覆盖 / 存在失效来源）→ `partial` 且 `traceable=False`；原因区分「部分失效，失效数量不计入可核实来源」与「有效来源未覆盖全部出库数量」。
- 有效与失效来源并存时，失效来源不因有效来源存在而被忽略。

分配模块同步口径：`AllocationTotals`、`ReceiptAllocationSummary`、`ProjectAllocationSummary`、`WbsMaterialSourceRow`、`WbsAllocationSummary` 增加 `valid_allocated_quantity` / `invalid_allocated_quantity`（WBS 另加 `total_invalid_allocated`、`invalid_allocation_count`，项目级另加 `uncovered_outbound_quantity`）；`remaining_quantity` 改为出库量 − 有效量。WBS 与项目级汇总只把有效来源计入有效汇总，失效来源单独统计。

前端展示：施工日志追溯链、出库来源分配面板、入库单反向去向分别展示「已登记分配总量 / 有效来源分配 / 失效来源分配 / 未覆盖出库量」，不再把登记总量当作有效来源数量；新增响应字段均为可选，兼容既有调用。

不改变历史数据：未删除历史分配、未自动重新分配、未修改库存流水 / 入库单 / 出库单 / 施工日志、未自动修复历史错误关联；失效判定仍在查询时动态计算。

### 11.3 新增测试

- 后端 `tests/test_inventory_source_allocation.py` 新增 13 项（FX01–FX13）：全有效全覆盖=full；全有效部分覆盖=partial；有效5+失效5/出库10=不可完整追溯；有效10+失效5/出库15=不忽略额外失效来源；全失效；冲销后原分配保留但查询失效；混合三量准确；项目隔离；查询不改分配与流水；WBS 汇总不计失效；项目级汇总不计失效；入库单反向去向标失效；重点回归「出库10，先分配有效5，再冲销另一笔已分配5的入库单 → 有效5、失效5、未覆盖5、不可完整追溯」。
- 前端新增 2 项：出库来源分配面板四量展示（登记 10 / 有效 5 / 失效 5 / 未覆盖 5）；施工日志追溯链「有效5+失效5+未覆盖5」不认定完整追溯并展示原因。

### 11.4 验证结果

- 后端专项 `tests/test_inventory_source_allocation.py` + `tests/test_site_material_trace.py`：**79 项全部通过**。
- 后端全量：**952 项全部通过**（排除项：`tests/test_b1_database.py`、`tests/test_infra_connections.py`、`tests/test_health.py::test_readiness_checks_real_dependencies`）。
- `ruff check app tests`：All checks passed；`mypy app`：Success（63 文件）。
- 前端专项：`inventory-allocation-panel.test.tsx` 21 项、`material-trace-panel.test.tsx` 17 项，**38 项通过**。
- 前端全量：**32 个文件 / 449 项全部通过**；`tsc --noEmit`、`eslint src tests`、`next build` 均通过。

### 11.5 边界

与第 9 节一致：继续 InMemory Repository，未新增 ORM / migration / 业务表字段，未执行业务库 DDL/DML；GD-06、GD-07、G0、B1/B2/B3 治理状态不变。

### 11.6 测试稳定性修正

Frontend CI 首轮在 `site-logs-workspace.test.tsx` / `testing-workspace.test.tsx` 出现既有用例偶发失败（`Unable to find an accessible element with the role "tabpanel"`）：用例在数据异步重载窗口内同步读取 `tabpanel`。修正为在 `waitFor` 内断言 tabpanel 及其内容，仅调整测试等待方式，未改产品代码与断言语义。

### 11.7 提交与 CI

- 功能修复提交：`fix(integration): exclude invalid allocations from traceable quantities` → `47033ee`
- 报告提交：`docs(reports): record fix-01 invalid allocation trace correction` → `242f1cb`
- 测试稳定性提交：`test(web): stabilize tabpanel assertions against async reload races` → `2b4f608`
- 报告补充提交：`docs(reports): record fix-01 ci results and test stabilization` → `6402515`（最新 HEAD，纯文档）
- Backend CI：Run `50627636823`（commit `242f1cb`）success，jobs `worker-test` / `api-test` / `compose-validate` 均 success。
- Frontend CI：首轮 Run `50627636866` failure（上述既有 tabpanel 竞态，与本修复断言无关）；修正后 Run `50628854316`（commit `2b4f608`）success，job `web-check` success。

## 12. FIX-02：来源分配有效性判定补齐 `record.status` 与入库方向

### 12.1 问题

FIX-01 让数量口径区分了有效与失效来源，但有效性判定本身不完整：`site_material_trace.py` 的 `_allocation_source_trace()` 只检查「入库流水存在 + `document_type == "receipt"` + 入库单未冲销」，**未检查分配记录 `record.status`**，也未校验入库方向；`inventory_source_allocation.py` 的 `_view()` 同样未检查 `record.status` 与方向。结果是 `status="source_invalid"` 的历史分配在追溯与分配查询中仍可能被判为有效，导致出库详情、入库详情、项目汇总、WBS 汇总与施工日志追溯口径不一致。

### 12.2 修复内容

`_allocation_source_trace()`（追溯服务）判定顺序：

1. `record.status != "active"` → 失效，原因 `REASON_ALLOCATION_INACTIVE`（“入库来源分配记录状态不是 active，已标记失效”）。
2. 入库流水不存在 / 不属于本项目 → 失效，原因 `REASON_ISSUE_SOURCE_INVALID`。
3. 入库流水 `document_type != "receipt"` 或方向不是入库 → 失效，原因 `REASON_ISSUE_SOURCE_INVALID`。
4. 入库单不存在 → 失效（原有）。
5. 入库单已冲销 → 失效，原因 `REASON_RECEIPT_REVERSED`（原有）。
6. 以上全部通过才 `traceable=True`。

失效来源的 `status` 统一回写为 `source_invalid`，与分配查询服务的视图一致。

`_view()`（分配查询服务）同步补齐：先判 `record.status != "active"`（`REASON_ALLOCATION_INACTIVE`），再判入库流水存在性（`REASON_INBOUND_MISSING`），再判 `document_type != INBOUND_ALLOCATABLE_TYPE` 或方向非入库（`REASON_SOURCE_INVALID`），随后沿用原有冲销判定。出库详情、入库详情、项目汇总、WBS 汇总、入库单反向去向均经 `_view()` 取数，施工日志追溯使用同一判定顺序，五处口径一致。

FIX-01 数量口径保持不变：登记总量 = 有效量 + 失效量；有效量只累计 `traceable=True` 的来源；失效量独立统计；未覆盖量 = 出库数量 − 有效量；有效量覆盖全部出库数量且无失效来源才为 `full`。`source_invalid` 记录既不计入有效量，也不能让出库状态成为 `full` 或让施工日志追溯成为 `traceable`。

### 12.3 新增测试

`apps/api/tests/test_inventory_source_allocation.py` 新增 10 项（FY01–FY10）：

1. active + 有效入库流水 + 未冲销入库单 → 有效来源、`full`、`traceable=True`。
2. `source_invalid` + 其他条件全部有效 → 仍为失效来源，`status="source_invalid"` 且原因为 `REASON_ALLOCATION_INACTIVE`。
3. `source_invalid` 不计入 `valid_allocated_quantity`（有效 5 / 登记 10）。
4. `source_invalid` 计入 `invalid_allocated_quantity`（失效 5、未覆盖 5）。
5. `source_invalid` 使出库分配状态为 `partial`，不得为 `full`。
6. `source_invalid` 使施工日志追溯 `traceable=False`，原因为「部分失效」。
7. 项目汇总不将 `source_invalid` 计入有效数量（有效 5 / 失效 5 / 完整分配出库数 0 / 未覆盖 5）。
8. WBS 汇总不将 `source_invalid` 计入有效数量（`total_allocated=5`、`total_invalid_allocated=5`）。
9. 入库单反向去向正确显示 `source_invalid` 与失效合计。
10. 多次查询不修改原始分配记录、库存流水与入库单。

测试通过测试专用辅助函数直接把已登记分配记录置为 `source_invalid`，模拟历史失效数据，复用既有夹具与 InMemory 仓储，未引入新的业务抽象。

### 12.4 验证结果

- 后端专项 `tests/test_inventory_source_allocation.py` + `tests/test_site_material_trace.py`：**89 项全部通过**（含 FIX-02 新增 10 项）。
- 后端全量：**962 项全部通过**（排除项：`tests/test_b1_database.py`、`tests/test_infra_connections.py`、`tests/test_health.py::test_readiness_checks_real_dependencies`）。
- `ruff check app tests`：All checks passed；`mypy app`：Success（63 文件）。
- 前端全量：**32 个文件 / 449 项全部通过**；`tsc --noEmit`、`eslint src tests`、`next build` 均通过（本次未改动前端代码）。

### 12.5 提交与 CI

- 功能修复提交：`fix(integration): reject inactive source allocations in trace` → `2bf77a4`（修改 `apps/api/app/modules/site_material_trace.py`、`apps/api/app/modules/inventory_source_allocation.py`、`apps/api/tests/test_inventory_source_allocation.py`）。
- Backend CI：Run `50631296901`（commit `2bf77a4`）success，jobs `worker-test` / `api-test` / `compose-validate` 均 success。
- Frontend CI：本次仅改动后端文件，前端 workflow 未触发；最后一次前端 CI 为 Run `50628854316`（commit `2b4f608`）success。

### 12.6 边界

- 未删除历史分配记录，未自动重新分配；未修改库存流水、入库单、出库单、施工日志与 WBS 数据。
- 未改动 P1-INTEGRATION-001 至 016 已关闭模块；未新增 ORM、Alembic migration 或业务表字段；未执行业务库 DDL/DML；继续使用 InMemory Repository。
- GD-06、GD-07、G0、B1/B2/B3 治理状态不变。
