# P1-INTEGRATION-015 采购验收与材料库存入库双向业务联动 实施报告

## 1. 基线与最终提交

| 项目 | 值 |
| --- | --- |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | main |
| 起始基线（origin/main） | `e0a5f43609fff0f176ae05c0fad81d21d2e70e29` |
| 功能提交 | `a84035d0bd7ec2d7a10943b4518d1862f1df3efe` — `feat(integration): link procurement acceptance with material receipts` |
| 报告提交 | `e0cb3cd5e8488f9b4c4ea1d4f2fa9e63f706fa73` — `docs(reports): add procurement material receipt integration report` |

开始前执行了 `git fetch origin --prune`，确认工作区干净、本地 main 与 origin/main 一致、远程未前进，因此以 `e0a5f43` 为实际基线。功能提交已推送，`origin/main` = `a84035d0bd7ec2d7a10943b4518d1862f1df3efe`。

## 2. 业务目标与本阶段范围

打通：采购订单 → 到货登记 → 到货验收 → 材料入库 → 库存台账，先建立**采购验收记录 ↔ 材料入库单**的可追溯关联、双向查询与业务数量校验。

源码核实结论（决定了设计边界）：

- 采购侧 `OrderLine` **没有** material_id 字段，`unit` 是自由文本；`AcceptanceRecord.lines` 是 `list[dict[str, str]]`（键 `order_line_id` / `name` / `accepted_quantity` / `rejected_quantity` / `issue`，数量为字符串）。
- 材料侧入库单 `Receipt` 有 `reversal_id` / `reversal_code` / `reversed_at`，**冲销后 status 仍为 `confirmed`**；`DocumentLine` 有 material_id / unit_id / unit_name。
- `Material.unit_id` 存的是**计量单位 ID 而非名称**，单位名必须经 `materials.get_unit(project_id, unit_id)` 取得。
- 系统**没有单位换算能力**。

因此采购明细与材料档案之间不存在既有的直接映射字段。本阶段新增一个**独立的关联登记仓储**（纯内存、不触碰业务表 / ORM / migration），要求调用方**显式提供** `order_line_id` 与 `material_id`，杜绝按名称或规格文本猜测映射。采购与库存核心状态机未做任何改造。

## 3. 修改文件清单

新增：

- `apps/api/app/modules/procurement_material_link.py` — 关联模型、数量规则、InMemory 关联仓储、只读摘要服务
- `apps/api/tests/test_procurement_material_link.py` — 后端专项测试 27 项
- `apps/web/src/app/(app)/procurement/material-link-panel.tsx` — 采购侧「入库关联」面板与材料侧「采购来源」面板
- `apps/web/tests/components/procurement-material-link.test.tsx` — 前端专项测试 16 项
- `docs/reports/P1_INTEGRATION_015_REPORT.md` — 本报告

修改：

- `apps/api/app/api/procurement.py` — 新增 `GET /projects/{project_id}/procurement/orders/{order_id}/material-links`、`POST /projects/{project_id}/procurement/material-links`（201）
- `apps/api/app/api/materials.py` — 新增 `GET /projects/{project_id}/materials/receipts/{receipt_id}/procurement-source`
- `apps/api/app/main.py` — 在 `create_app()` 装配 `app.state.procurement_material_link_repository` / `_service`
- `apps/web/src/lib/api-client.ts` — 新增关联相关类型与 `getOrderMaterialLinks`、`getMaterialReceiptProcurementSource`
- `apps/web/src/app/(app)/procurement/receipts-section.tsx` — 订单详情挂载「入库关联」面板；支持深链 `orderId`
- `apps/web/src/app/(app)/procurement/procurement-workspace.tsx` — 读取 `?projectId=&orderId=` 深链并下传
- `apps/web/src/app/(app)/materials/document-sections.tsx` — 入库单详情挂载「采购来源」面板；支持深链 `receiptId`
- `apps/web/src/app/(app)/materials/materials-workspace.tsx` — 读取 `?projectId=&receiptId=` 深链；项目切换时清除旧项目深链

## 4. 业务数量校验规则

数量统一用 `Decimal` 计算，并 `_quantity()` 归一为三位小数（ROUND_HALF_UP），避免浮点误差。

单条验收明细的可入库数量：

```
可入库数量 = max(0, 验收合格数量 - 已退货数量)
已占用数量 = 该明细上 status=active 的关联数量之和
剩余可入库 = 可入库数量 - 已占用数量
```

落地规则：

| 规则 | 实现 |
| --- | --- |
| 入库量 ≤ 验收可入库量 | 关联写入时校验 `quantity ≤ 剩余可入库`，超出抛 `BusinessRuleError`（422） |
| 到货登记量 ≠ 已验收量 | 可入库量只取验收记录 `accepted_quantity`，从不读取到货登记数量 |
| 拒收量不计入可入库 | `rejected_quantity` 完全不参与计算 |
| 同一验收量不得重复消耗 | 剩余量扣除全部 active 关联（含草稿与已冲销入库单占用量） |
| 分批累计不超验收量 | 每次写入按当前累计占用重算剩余量 |
| 退货纳入计算 | 退货明细按 `order_line_id` 汇总，从验收合格量中扣减 |
| 冲销不重复增库存 | 冲销后的入库单关联仍计入占用，不释放可入库量 |
| 同 project_id | 采购订单、到货批次、验收记录、材料入库单、材料档案全部限定同一 `project_id`，跨项目抛 `BusinessRuleError`（「关联数据不属于当前项目」） |
| 必须显式材料映射 | 调用方必须提供 `order_line_id` + `material_id`，缺失即拒绝；不存在按名称/规格猜测的路径 |
| 单位必须一致 | 采购明细单位名 vs `materials.get_unit()` 取到的单位名，不一致直接拒绝（「系统不支持单位换算」）；单位不存在同样拒绝 |

数量与校验集中在 `acceptance_quantities()` 与仓储 `create()` 中，Service 层只做只读汇总。

## 5. 幂等与并发安全设计

- **幂等 / 重复拒绝**：同一 `(material_receipt_id, acceptance_id, order_line_id)` 重复关联抛 `ConflictError`（409，「该入库单已关联此验收明细，不允许重复关联」），不会重复生成关联记录。
- **锁内快照、锁外 Lookup**：跨仓储读取（采购仓储、材料仓储）全部在关联仓储 `RLock` **之外**完成，先取快照再进入锁内校验与写入，**不存在跨仓储锁嵌套**。
- **并发防超量**：数量校验与写入在同一把 `RLock` 内完成。专项测试以 6 个同载荷并发请求验证：仅 1 个 201，其余 5 个 409，累计占用不超验收量。
- **只读保证**：Service 不调用任何入库 / 确认 / 冲销接口。测试断言查询前后库存与库存流水不变（流水仍为 1 条）。
- **返回深拷贝**：所有返回值深拷贝，调用方修改不会污染仓储内部状态，专项测试覆盖。
- **状态区分**：材料侧返回 `is_procurement` / `lookup_available` / `message`，区分「非采购来源」「关联不存在」「Lookup 不可用」；采购侧入库单不可用时返回 `available=false` + `error_code` + `message`，前端明确提示且不伪造仓库与日期。
- **未开放增库存的关联写操作**：关联登记只写关联记录本身，**不触发任何库存变动**；库存增加仍需走既有入库确认与库存流水流程。

## 6. 测试结果

### 后端（`apps/api`）

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| 专项 | `pytest tests/test_procurement_material_link.py` | 27 passed |
| 回归（procurement / materials） | `pytest tests/test_procurement.py tests/test_materials.py tests/test_procurement_material_link.py` | 75 passed |
| 全量 | `pytest`（见下方排除项） | 860 passed, 1 deselected |

全量命令：

```
.\.venv\Scripts\python.exe -m pytest -q --no-header -p no:warnings \
  --ignore=tests/test_b1_database.py \
  --ignore=tests/test_infra_connections.py \
  --deselect tests/test_health.py::test_readiness_checks_real_dependencies
```

专项覆盖的 27 项：验收记录查询关联入库单、入库单查询采购来源、分批入库、多张入库单累计、超量拒绝、拒收量不入库、未验收量不入库、同一验收量重复消耗拒绝、重复关联拒绝、幂等请求不重复生成、跨项目关联拒绝、跨项目反向查询隔离、材料映射缺失拒绝、单位不一致拒绝、退货后可用量正确、冲销后占用正确、普通非采购入库兼容、Lookup 不可用明确失败、深拷贝保护、查询不改库存、并发重复关联安全等。

### 前端（`apps/web`）

| 范围 | 命令 | 结果 |
| --- | --- | --- |
| 专项 | `vitest run tests/components/procurement-material-link.test.tsx` | 16 passed |
| 全量 | `vitest run` | 409 passed（30 个测试文件） |

专项 16 项覆盖：采购侧展示入库单编号/仓库/日期/状态/明细数量、批次与验收条数、入库单详情入口保留项目、一张验收关联多张入库单、空状态、入库单不可用提示、加载失败提示；材料侧展示采购订单/供应商/批次/验收与可入库数量、采购订单明细与跳转、普通入库单显示非采购来源、采购数据不可用、加载失败、加载中→结果、深链自动打开、旧入库单迟到结果不污染、项目切换清除旧详情。

## 7. 静态检查

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `python -m ruff check app tests` | All checks passed |
| Mypy | `python -m mypy app` | Success: no issues found in 59 source files |
| TypeScript | `tsc --noEmit` | 通过 |
| ESLint | `eslint src` | 通过 |
| Next.js production build | `next build` | 通过（30 个页面预渲染） |

## 8. 未执行项及原因

- `tests/test_b1_database.py`、`tests/test_infra_connections.py`、`tests/test_health.py::test_readiness_checks_real_dependencies`：需要真实业务数据库 / 外部基础设施连接，本地环境缺失，**未执行**，不计入通过数。
- 未执行任何业务数据库 DDL/DML，也未连接业务库执行写操作。

## 9. CI Run 与 Job 结论

功能提交 `a84035d` 触发两个工作流，均为 **success**：

| 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | 50576682997 | success | api-test => success；worker-test => success；compose-validate => success |
| frontend-ci | 50576682984 | success | web-check => success |

（报告提交为 docs-only，按仓库规则不触发 CI。）

## 10. 数据库边界

- 未新增 ORM 模型、未新增或修改 Alembic migration、未新增或修改任何业务表字段。
- 关联数据保存在进程内 InMemory Repository，与采购、材料模块现有内存仓储一致，服务重启后清空。
- 未执行任何业务数据库 DDL/DML，未连接业务库做写操作。

## 11. 仍未完成的业务能力

- 关联登记目前只有后端 `POST` 接口，前端尚未提供「手工建立关联」表单（当前前端只做双向只读展示与跳转）。
- 没有自动建立关联的能力（不按名称/规格自动匹配采购明细与材料档案），需要业务方显式指定映射。
- 无单位换算：单位不一致时直接拒绝，跨单位入库需要先统一采购单位或补齐换算能力。
- 关联记录的撤销 / 解绑接口尚未提供。
- 关联记录仍在内存中，未持久化；与采购、材料现有内存数据同生命周期。
- 采购订单、到货批次、验收记录、入库单之间的**状态联动**（如入库后自动回写采购到货状态）未实现，本阶段不修改采购与库存状态机。
