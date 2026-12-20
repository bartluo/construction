# P1-INTEGRATION-016 材料入库与现场物料消耗全链路追溯 实施报告

## 1. 基线与提交

| 项 | 值 |
| --- | --- |
| 仓库 | `https://github.com/bartluo/construction.git` |
| 分支 | `main` |
| 基线提交 | `3184748`（P1-INTEGRATION-015-FIX-01 完成态） |
| 功能提交 | `b4eb359` feat(integration): trace site material usage to procurement receipts |
| CI 修复提交 | `6d35cb7` ci(web): type fetch mock in material trace panel test |
| 报告提交 | 见第 9 节（`docs(reports): add site material traceability report`） |

本阶段未重审、未改动 P1-INTEGRATION-001 至 015 已关闭范围，仅在其之上新增只读追溯能力。

## 2. 业务链实现范围

目标链：采购订单 → 到货验收 → 材料入库单 → 库存流水 → 施工日志物料使用记录 → WBS 施工任务。

本阶段实际实现的能力与边界：

| 链路段 | 是否可核实 | 依据 |
| --- | --- | --- |
| 施工日志 → 物料使用记录 | 可追溯 | 日志详情 `material_records` 中的真实记录 ID |
| 物料使用记录 → 库存出库流水 | 可追溯（需显式登记） | 新增只读关联登记（使用记录 ID + 出库流水 ID） |
| 库存出库流水 → 领料单 | 可追溯 | 流水 `reference_document_id/code`（`document_type=issue`） |
| 领料单 → 材料入库单 | **不可追溯** | 现有模型无任何字段表达该关系，按决定不补模型 |
| 材料入库单 → 库存入库流水 | 可追溯 | 流水 `document_type=receipt`、`document_id` = 入库单 ID |
| 材料入库单 → 采购订单 / 到货批次 / 验收 | 可追溯 | 复用 P1-INTEGRATION-015 `ProcurementMaterialLinkService` |
| 施工日志 / WBS / 项目汇总 | 可追溯（含不可核实计数） | 使用记录按 `wbs_task_id`、项目聚合 |

关键结论：**出库段与入库段之间没有显式关联字段**。因此「某次现场消耗对应哪张入库单」在现有模型下不可证明，接口与界面统一返回「不可追溯」原因，不拼接、不猜测。

## 3. 复用的现有模块与接口

| 复用对象 | 用途 |
| --- | --- |
| `app.state.project_repository` | 项目存在性与归属校验 |
| `app.state.site_log_repository`（`get_raw_log`） | 读取施工日志与物料使用记录 |
| `app.state.materials_repository` | 库存流水、入库单、物料主数据（只读） |
| `app.state.procurement_repository` | 采购订单、到货批次（只读） |
| `app.state.task_repository`（`get_raw`） | WBS 任务编码与名称 |
| `app.state.procurement_material_link_service`（015） | 入库单 → 采购来源（订单、批次、验收） |
| `materials` 出库/入库状态机 | 冲销、退料判定口径，本阶段不修改 |
| 前端 `ProcurementSourcePanel` 模式 | 加载/错误/空状态与 `describeApiError` 复用 |

未新增 ORM、迁移或业务表字段，未改造材料、库存、施工日志、WBS 的核心状态机。

## 4. 新增文件与修改文件

新增：

- `apps/api/app/modules/site_material_trace.py`：关联登记仓储、只读追溯视图与服务。
- `apps/api/app/api/site_material_trace.py`：路由。
- `apps/api/tests/test_site_material_trace.py`：后端专项测试。
- `apps/web/src/app/(app)/site-logs/material-trace-panel.tsx`：施工日志「材料来源追溯」与入库单「使用去向」两个面板。
- `apps/web/tests/material-trace-panel.test.tsx`：前端专项测试。

修改：

- `apps/api/app/main.py`：装配 `site_material_usage_link_repository`、`site_material_trace_service`，注册路由。
- `apps/web/src/lib/api-client.ts`：追溯类型与 `getSiteLogMaterialTrace`、`getReceiptUsageDestinations`、`getWbsMaterialTrace`、`getProjectMaterialTrace`。
- `apps/web/src/app/(app)/site-logs/sections.tsx`：材料使用记录区域嵌入「材料来源追溯」。
- `apps/web/src/app/(app)/materials/document-sections.tsx`：入库单详情嵌入「使用去向」。
- `apps/web/tests/components/site-logs-workspace.test.tsx`：mock 补齐新导出。

## 5. 接口

前缀 `/api/v1/projects/{project_id}/material-trace`，全部限定同一 `project_id`：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `""` | 项目级追溯摘要（使用记录数、可核实/不可核实数、合计数量、按物料聚合） |
| GET | `/site-logs/{site_log_id}` | 施工日志追溯（日志、WBS 任务、逐条使用记录与关联） |
| GET | `/site-logs/{site_log_id}/usages/{usage_record_id}` | 单条使用记录追溯 |
| GET | `/wbs/{wbs_task_id}` | WBS 任务材料使用汇总 |
| GET | `/receipts/{receipt_id}` | 材料入库单使用去向（反向追溯） |
| GET | `/links` | 关联登记列表 |
| POST | `/links` | 登记「使用记录 ↔ 库存出库流水」关联（唯一写操作，仅写关联登记，不改业务记录） |

关联登记校验：同项目、同物料、流水方向必须为 `out`、`document_type` 不得为 `receipt_reverse`/`transfer`、重复登记 409、累计关联量不得超过流水数量 422。

## 6. 追溯关系与数量口径

- **登记使用数量**：施工日志 `used_quantity` 原样（两位小数），未登记时为 `null`，界面显示「未登记」。
- **已关联出库数量**：该使用记录关联流水数量的合计（三位小数）。
- **差异（登记−出库）**：分别展示，不认定两者相等；差异非零时提示「需人工核实，系统不自动修正」；登记为空时显示「无法核对」。
- **关联数量上限**：单条关联量 = `min(登记使用量, 流水剩余可关联量)`，保证多条使用记录共用一个流水时不重复计量。
- **WBS / 项目汇总**：按 `wbs_task_id`、物料 ID 聚合，同时输出 `untraceable_count`，避免「汇总看起来完整」的误导。
- **入库单使用去向**：只统计已建立出库关联的流水，其余计入 `unlinked_movement_count`，明确「入库 ≠ 消耗」。

## 7. 不可追溯情况

服务内置不可追溯原因常量（如实返回，不推断）：

| 常量 | 文案 |
| --- | --- |
| `REASON_NO_MATERIAL` | 使用记录未登记物料ID，无法定位物料来源 |
| `REASON_NO_LINK` | 该使用记录未登记任何库存出库关联，无法证明出库来源 |
| `REASON_REVERSED_MOVEMENT` | 关联的库存流水为入库冲销流水，不能作为现场消耗来源 |
| `REASON_ISSUE_NO_INBOUND` | 出库流水来自领料单，领料单未登记入库凭据，无法追溯到材料入库单 |
| `REASON_RECEIPT_REVERSED` | 材料入库单已冲销，入库凭据不再有效 |
| `REASON_NO_PROCUREMENT` | 该入库单未登记采购来源关联，无法追溯到采购订单 |
| `REASON_MOVEMENT_MISSING` | 关联的库存流水不存在或不属于当前项目 |

本阶段最主要的不可追溯项是 `REASON_ISSUE_NO_INBOUND`：现场消耗经领料出库实现，出库侧可追溯到领料单，入库侧可追溯到入库单与采购链，但两段之间缺少显式关联，系统如实标记为不可追溯。

## 8. 测试结果

后端（`apps/api`，全部实际执行）：

| 范围 | 结果 |
| --- | --- |
| 专项 `tests/test_site_material_trace.py` | 36 项通过 |
| 回归（015 关联、采购、材料、施工日志、WBS） | 217 项通过 |
| 全量（排除 `test_b1_database.py`、`test_infra_connections.py`、真实依赖就绪检查） | 909 项通过 |

专项覆盖：完整采购来源追溯、入库可追采购但无使用去向、非采购入库、一张入库单多条流水、一条日志多种材料、多日志同一材料、WBS 汇总与过滤、数量差异两种情形、未登记数量、无关联、无物料 ID、冲销入库单、冲销/退料流水拒绝关联、未知流水 404、他日志使用记录 422、物料不一致 422、跨项目 404 与摘要隔离、深拷贝、并发读取、查询不改库存与流水数、入库单反向去向、项目摘要、未知 WBS 404、空日志显式状态、重复关联 409、并发关联不超流水数量。

前端（`apps/web`，全部实际执行）：

| 范围 | 结果 |
| --- | --- |
| 专项 `tests/material-trace-panel.test.tsx` | 17 项通过 |
| 全量 | 428 项通过（31 个测试文件） |

前端专项覆盖：加载中、请求路径、日志与 WBS 信息、登记与出库数量分别展示、差异提示、未登记无法核对、出库/领料单展示与入库段不可追溯提示、入库单与采购订单深链、空状态、接口错误、项目切换丢弃迟到响应、入库单面板加载、入库不等于消耗提示、使用去向跳回施工日志、冲销标记、错误状态、切换单据丢弃迟到响应。

## 9. 静态检查

| 检查 | 结果 |
| --- | --- |
| Ruff `check app tests` | 通过（0 问题） |
| Mypy `app` | 通过（0 错误） |
| TypeScript `tsc --noEmit` | 通过 |
| ESLint `src tests` | 通过 |
| Next.js `build` | 通过（编译成功，27/27 静态页生成） |

## 10. CI Run 与 Job 结果

| 提交 | Workflow | Run ID | 结论 | Job |
| --- | --- | --- | --- | --- |
| `b4eb359` | backend-ci | 50596840183 | success | api-test / compose-validate / worker-test 全部 success |
| `b4eb359` | frontend-ci | 50596840116 | failure | web-check 的 TypeScript type check 失败：测试内 fetch mock 未声明参数，CI 的 `tsc` 报 TS2493 |
| `6d35cb7` | frontend-ci | 50597124307 | success | web-check success |
| `6d35cb7` | backend-ci | 未触发 | — | 该提交仅改动前端测试文件，workflow 未运行；后端 CI 结论以 `b4eb359` 的 50596840183 为准 |

说明：`b4eb359` 的前端失败为测试代码类型标注问题，不影响功能实现；已通过 `6d35cb7` 修复并以 50597124307 复验成功。修复后本地以 `tsc --noEmit --incremental false` 全量复检通过。报告提交 `d4736c5` 仅含文档，workflow 未触发（`gh run list --commit d4736c5` 为空），不改变上述结论。

## 11. 数据库边界及未执行项

- 继续使用现有 InMemory Repository，未新增 ORM、迁移或业务表字段。
- 未执行业务数据库任何 DDL/DML，未连接业务数据库进行写操作。
- 未新增库存扣减、补记、自动对账或自动修正施工日志的行为。
- 未删除既有功能与测试；唯一既有测试文件改动是补齐 mock 导出。
- 出库 → 入库单的关联因模型缺失按决定标记不可追溯，未补模型、未猜测。
- 未执行项：真实数据库就绪检查（`test_b1_database.py`、`test_infra_connections.py`、`test_readiness_checks_real_dependencies`）与本阶段范围无关，维持原有排除口径。
