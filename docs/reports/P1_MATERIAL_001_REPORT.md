# P1-MATERIAL-001 物料管理模块实施报告

## 一、交付信息

| 项目 | 值 |
| --- | --- |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | `main` |
| 开发基线 | `3ebe7e8077505751684c00fe8fc1c99aa46b0e4b` |
| fetch 核对 | 开发前与报告提交前均执行 `git fetch origin --prune`，远程 `main` 与本地基线一致，无他人新增提交 |
| 功能代码 HEAD | `f143191b355310cb8ad5f1475a3e31388310cd47` |
| 功能代码提交 | `f143191 feat(materials): add inventory management workspace and domain` |
| 报告提交 | `9066b6a docs(materials): add P1 material delivery report` |
| CI 证据回填提交 | `9634a9d docs(materials): backfill CI run evidence` |
| 存储方式 | 进程内内存存储；服务重启后数据全部丢失 |

本阶段未修改项目管理、WBS、成本和已验收采购模块的业务实现。

## 二、功能完成清单

业务闭环已实现：物料档案 → 分类与规格 → 仓库库存 → 入库 → 出库 → 调拨 → 盘点 → 库存预警 → 项目领用 → 退库 → 库存流水追溯。

### 1. 物料档案

- 支持物料新增、编辑、查询、停用和受控删除。
- 物料编码由后端在锁内按 `MAT-YYYYMMDD-NNNN` 自动生成，项目内唯一。
- 字段包含名称、分类、计量单位、规格型号、品牌、技术参数、备注和最低库存预警值。
- 支持按编码、名称、分类、规格进行后端搜索。
- 停用物料不能用于新的入库、出库、调拨、盘点、领用和退库单据。
- 已存在库存、流水或业务历史的物料禁止删除。

### 2. 分类与计量单位

- 实现多级物料分类，校验父级存在、父级启用、禁止自引用和循环父级。
- 支持分类新增、编辑、停用和删除；存在下级分类或关联物料时禁止删除。
- 支持计量单位新增、编辑、停用和删除；被物料引用时禁止删除。
- 物料必须绑定有效且启用的计量单位，库存记录和流水保留单位快照。

### 3. 仓库管理

- 支持项目仓库新增、编辑、停用和受控删除。
- 仓库编码在项目内唯一。
- 字段包含仓库名称、地址、负责人、联系方式和备注。
- 停用仓库不能参与新单据；存在库存、流水或业务单据时禁止删除。
- 所有查询和写入均带 `project_id` 范围，项目之间数据隔离。

### 4. 库存账与库存流水

- 建立物料 × 仓库维度库存账。
- 库存字段包含当前库存、可用库存、锁定数量、累计入库、累计出库、最低库存预警值和最近库存变动时间。
- 可用库存 = 当前库存 - 锁定数量。
- 库存不能为负，出库、领用和调拨不能超过可用库存。
- 所有库存变化必须关联业务单据，并追加库存流水。
- 流水记录变动前数量、变动后数量、单据类型、单据编号、经办人、原因、日期和对方仓库。
- 不提供直接修改库存余额的接口，不能绕过业务流水改账。

### 5. 入库管理

- 支持普通入库单草稿、编辑、详情、列表、确认和冲销。
- 入库单支持多物料明细，记录仓库、日期、来源供应商、经办人、原因、备注。
- 确认后增加库存和累计入库，并为每条明细追加入库流水。
- 草稿可修改；确认后不可覆盖原始记录。
- 错误入库通过冲销生成反向流水和冲销单据关联，历史记录保留。
- 重复确认和重复冲销具备幂等保护。

### 6. 出库管理

- 支持普通出库单草稿、编辑、详情、列表和确认。
- 出库单支持多物料明细，记录仓库、日期、领用人、部门、使用部位、经办人、原因和备注。
- 确认前完整校验全部明细可用库存。
- 库存不足时整单拒绝，不产生部分扣减。
- 确认后扣减库存和累计出库；重复确认不重复扣减。
- 已确认出库单不可直接删除或覆盖。

### 7. 仓库调拨

- 支持调出仓库、调入仓库和多物料明细。
- 禁止同一仓库调拨到自身。
- 状态机为 `draft → confirmed → completed`。
- 确认时先完整校验库存，再锁定调出仓库数量；库存不足时不产生锁定或库存变化。
- 完成时在同一原子操作中释放锁定、扣减调出库存、增加调入库存，并追加两端流水。
- 重复完成不重复变动库存，保留完整调拨历史。

### 8. 库存盘点

- 支持按仓库创建盘点单，记录系统账面数量、实际数量、差异数量和盘盈/盘亏结果。
- 盘点单状态为 `draft → submitted → confirmed`。
- 自动计算差异：实际数量 - 账面数量；正数为盘盈，负数为盘亏。
- 存在差异时必须填写盘点原因。
- 确认后通过库存调整流水更新库存；重复确认不重复调整。
- 任意校验失败时整单不写入、不调整库存。

### 9. 库存预警

- 支持在物料档案和具体库存账上设置最低库存预警值。
- 预警由后端在查询时根据真实库存动态计算：当前库存小于或等于阈值即预警。
- 展示当前库存、预警阈值、缺口数量和阈值来源。
- 支持按仓库、物料分类筛选。
- 库存恢复后预警自动消失，不依赖前端静态标记。

### 10. 项目领用与退库

- 支持项目领用申请草稿、编辑、详情、列表、确认和后端汇总。
- 领用记录仓库、领用人、使用部门、使用部位、用途、日期、经办人和多物料明细。
- 确认前校验全部明细可用库存，确认后扣减库存并追加流水。
- 退库必须关联原始领用单和仓库，记录退库数量、原因、日期、经办人和备注。
- 退库确认后增加仓库库存并保留原始领用单关联。
- 领用汇总由后端按物料统计草稿数量、已确认数量、单据数和明细数。

## 三、API 清单

统一前缀：`/api/v1/projects/{project_id}/materials`。所有接口均先校验项目存在，使用统一响应信封、异常处理和分页结构。

| 资源 | 方法与路径 | 说明 |
| --- | --- | --- |
| 总览 | `GET /overview` | 后端计算分类、单位、物料、仓库、库存、流水和单据统计 |
| 分类 | `GET/POST /categories`；`GET/PATCH/DELETE /categories/{category_id}`；`POST /categories/{category_id}/disable` | 多级分类查询、新增、详情、编辑、停用、删除 |
| 计量单位 | `GET/POST /units`；`GET/PATCH/DELETE /units/{unit_id}`；`POST /units/{unit_id}/disable` | 单位查询、新增、详情、编辑、停用、删除 |
| 物料 | `GET/POST /materials`；`GET/PATCH/DELETE /materials/{material_id}`；`POST /materials/{material_id}/disable` | 物料档案查询、新增、详情、编辑、停用、删除 |
| 仓库 | `GET/POST /warehouses`；`GET/PATCH/DELETE /warehouses/{warehouse_id}`；`POST /warehouses/{warehouse_id}/disable` | 仓库查询、新增、详情、编辑、停用、删除 |
| 库存 | `GET /stocks`；`GET /stocks/{material_id}/{warehouse_id}`；`PATCH /stocks/{material_id}/{warehouse_id}/min-stock` | 库存查询、单账查询、最低库存设置 |
| 流水 | `GET /movements` | 按物料、仓库、单据类型和日期查询追加式库存流水 |
| 入库 | `GET/POST /receipts`；`GET/PATCH /receipts/{receipt_id}`；`POST /receipts/{receipt_id}/confirm`；`POST /receipts/{receipt_id}/reverse` | 入库草稿、编辑、确认、详情、冲销 |
| 出库 | `GET/POST /issues`；`GET/PATCH /issues/{issue_id}`；`POST /issues/{issue_id}/confirm` | 出库草稿、编辑、确认、详情 |
| 调拨 | `GET/POST /transfers`；`GET /transfers/{transfer_id}`；`POST /transfers/{transfer_id}/confirm`；`POST /transfers/{transfer_id}/complete` | 调拨创建、锁定、完成和详情 |
| 盘点 | `GET/POST /stocktakes`；`GET/PATCH /stocktakes/{stocktake_id}`；`POST /stocktakes/{stocktake_id}/submit`；`POST /stocktakes/{stocktake_id}/confirm` | 盘点草稿、提交、确认、详情 |
| 预警 | `GET /alerts` | 后端实时计算库存预警，支持仓库和分类筛选 |
| 领用 | `GET/POST /requisitions`；`GET /requisitions/summary`；`GET/PATCH /requisitions/{requisition_id}`；`POST /requisitions/{requisition_id}/confirm` | 项目领用、确认、详情和汇总 |
| 退库 | `GET/POST /returns`；`GET /returns/{return_id}`；`POST /returns/{return_id}/confirm` | 退库登记、确认和详情 |

本阶段共实现 62 个物料 API 路由。

## 四、页面清单

前端路由：`/materials`，由 `MaterialsWorkspace` 提供 12 个工作区，全部接入真实 API。

| 页面区域 | 主要组件 | 能力 |
| --- | --- | --- |
| 物料总览 | `OverviewSection` | 后端统计卡片、单据数量、库存与流水数量、内存数据提示 |
| 物料档案 | `MaterialsSection` | 新增、编辑、停用、删除、搜索、分类/单位选择、详情 |
| 分类与单位 | `CatalogsSection` | 多级分类和计量单位维护、停用、删除、层级校验提示 |
| 仓库管理 | `WarehousesSection` | 仓库新增、编辑、停用、删除、搜索和详情 |
| 库存查询 | `StocksSection` | 库存账筛选、物料/仓库查询、最低库存设置、详情 |
| 入库管理 | `ReceiptsSection` | 入库单新增、编辑、确认、冲销、明细和详情 |
| 出库管理 | `IssuesSection` | 出库单新增、编辑、库存确认、明细和详情 |
| 仓库调拨 | `TransfersSection` | 调拨创建、确认锁定、完成入库、两端仓库展示 |
| 库存盘点 | `StocktakesSection` | 盘点创建、提交、确认、盘盈盘亏和原因管理 |
| 库存预警 | `AlertsSection` | 后端预警列表、仓库/分类筛选、缺口和阈值展示 |
| 项目领用与退库 | `RequisitionsSection` | 领用、确认、汇总、退库登记与退库确认 |
| 库存流水 | `MovementsSection` | 按物料、仓库、单据类型、日期查询流水和余额追溯 |

页面提供加载中、空状态、错误提示、重试、操作确认、保存中防重复提交、搜索筛选和分页。项目切换时清空旧项目数据并重新加载，前端不计算或修改库存余额。

## 五、Repository 设计

- `apps/api/app/modules/materials.py` 定义 `MaterialsRepository` Protocol 和 `InMemoryMaterialsRepository`。
- 内存结构按项目隔离：分类、单位、物料、仓库、单据均使用项目维度字典；库存键为 `(material_id, warehouse_id)`；流水按项目追加保存。
- 读操作返回 Pydantic 深拷贝，避免调用方修改仓储内部状态。
- 单个 `RLock` 保护自动编号、项目数据写入、库存锁定、库存余额变化和单据状态流转。
- 编号在锁内按项目和日期递增，删除历史记录后不复用编号。
- 跨库存、跨仓库和多明细操作先完成全部业务校验，再统一写入；异常路径不产生部分库存、锁定或流水。
- 所有数量使用 `Decimal`，统一量化到 `0.001`，采用 `ROUND_HALF_UP`，不使用 float 累计。
- API 层仅负责项目范围、请求模型、分页和统一响应；业务规则集中在 Repository。

## 六、库存核心计算规则

1. 数量精度：所有数量统一为三位小数，非法或非有限数值拒绝。
2. 当前库存：所有已确认入库、出库、调拨、盘点、领用、退库流水的累计结果。
3. 可用库存：`available_quantity = quantity - locked_quantity`。
4. 锁定库存：调拨确认时增加，调拨完成或失败规则回滚时释放；锁定数量不能大于当前库存。
5. 累计入库：入库确认和退库确认增加；累计出库：出库、领用和调出完成增加。
6. 出库/领用：同一单据内相同物料先汇总需求数量，再与可用库存比较。
7. 调拨完成：调出仓扣减与调入仓增加在同一锁和同一业务操作中完成。
8. 盘点差异：`variance = actual_quantity - system_quantity`；盘盈为正、盘亏为负。
9. 预警阈值：库存账单独阈值优先，否则使用物料档案阈值；`quantity <= threshold` 时触发。
10. 流水追溯：每次余额变化均保存变动前/后数量和来源单据，库存余额可由流水还原。
11. 幂等规则：已确认单据再次确认直接返回当前状态，不重复生成流水或变动库存。
12. 原子规则：任一明细或校验失败，整单失败，不留下锁定、余额、流水或单据部分写入。

## 七、测试实际结果

### 后端

执行目录：`apps/api`。

| 命令 | 结果 |
| --- | --- |
| `ruff check app tests` | 通过，All checks passed |
| `mypy app` | 通过，Success: no issues found in 32 source files |
| `pytest -v --ignore=tests/test_b1_database.py` | 通过，178 passed，2 个第三方库弃用警告 |

新增 `tests/test_materials.py` 共 24 项测试，覆盖：

- 物料新增、编辑、停用、重复编码。
- 分类层级、循环父级和单位引用校验。
- 仓库新增、停用、删除保护和项目隔离。
- 入库增加库存、出库扣减库存、库存不足拒绝。
- 重复确认不重复变更库存。
- 调拨两端库存原子变化、库存不足无部分锁定或更新、同仓调拨拒绝。
- 盘盈、盘亏、差异原因和重复确认保护。
- 预警触发与恢复。
- 项目领用扣减、退库恢复和后端领用汇总。
- 库存流水完整性、入库冲销和幂等。
- 并发编号唯一、并发库存不超卖。
- 任意失败操作无部分写入、停用物料拒绝新单据、删除保护、分页和总览。

项目管理、WBS、成本、采购等既有后端测试已随全量 Pytest 回归通过。未授权数据库测试 `test_b1_database.py` 继续排除，未执行数据库连接或迁移测试。

### 前端

执行目录：`apps/web`。

| 命令 | 结果 |
| --- | --- |
| `npx next lint` | 通过，No ESLint warnings or errors |
| `npx tsc --noEmit` | 通过，无 TypeScript 错误 |
| `npx vitest run` | 通过，13 个测试文件、98 项测试全部通过 |
| `npx next build` | 通过，15/15 静态页面生成，`/materials` 路由正常产出 |

新增 `materials-workspace.test.tsx` 共 7 项测试，覆盖物料新增编辑查询、分类和仓库管理、入库和出库流程、调拨流程、盘点流程、预警展示、项目领用与退库、库存流水查询、API 错误、空状态、加载状态和项目切换隔离。

本地首次生产构建曾因 Windows 下 `.next/standalone` 缓存目录权限出现 `EPERM`；隔离旧 `.next` 缓存后全新构建通过。该问题为本地文件系统缓存问题，不是代码或 CI 配置问题。

## 八、GitHub Actions 运行结果

以下结果来自 GitHub Actions 真实运行，验证提交为 `9066b6a231c7b69ee92296df92854b3954dfb4cf`。未删除测试、未降低测试标准、未跳过失败 Job，也未修改 CI 规则。

| 工作流 | Run ID | 状态 | Job 结果 |
| --- | --- | --- | --- |
| backend-ci | [`49273158266`](https://github.com/bartluo/construction/actions/runs/49273158266) | success / completed | `api-test` ✓、`worker-test` ✓、`compose-validate` ✓ |
| frontend-ci | [`49273158343`](https://github.com/bartluo/construction/actions/runs/49273158343) | success / completed | `web-check` ✓ |

Job 明细：

- `api-test`（Job ID `151596359964`）：Ruff、Mypy、无数据库实施授权口径的 Pytest 全部通过。
- `worker-test`（Job ID `151596360442`）：Ruff 和真实 Redis Worker Pytest 全部通过。
- `compose-validate`（Job ID `151596360352`）：Docker Compose 配置校验通过。
- `web-check`（Job ID `151596360078`）：ESLint、TypeScript、Vitest、Next.js production build 全部通过。

GitHub 仅提示既有 Action 使用 Node.js 20 并由 runner 强制运行在 Node.js 24 的弃用注解，不影响任何 Job 结论。

## 九、变更文件清单

功能代码提交 `f143191b355310cb8ad5f1475a3e31388310cd47` 包含 12 个文件：

### 后端

- `apps/api/app/modules/materials.py`
- `apps/api/app/api/materials.py`
- `apps/api/app/main.py`
- `apps/api/tests/test_materials.py`

### 前端

- `apps/web/src/lib/api-client.ts`
- `apps/web/src/app/(app)/materials/page.tsx`
- `apps/web/src/app/(app)/materials/types.tsx`
- `apps/web/src/app/(app)/materials/shared.tsx`
- `apps/web/src/app/(app)/materials/catalog-sections.tsx`
- `apps/web/src/app/(app)/materials/document-sections.tsx`
- `apps/web/src/app/(app)/materials/materials-workspace.tsx`
- `apps/web/tests/components/materials-workspace.test.tsx`

### 报告

- `docs/reports/P1_MATERIAL_001_REPORT.md`

## 十、数据库治理状态声明

本阶段未取得数据库实施授权，严格保持治理红线：

- 未连接本地业务 PostgreSQL。
- 未访问此前已经存在的九张业务表。
- 未新增 SQLAlchemy 业务 ORM。
- 未新增或修改 Alembic Migration。
- 未执行 DDL、DML、migration upgrade 或 downgrade。
- 未修改 RLS、数据库角色、权限或数据库治理文件。
- 未将 InMemory Repository 替换为数据库实现。
- 未删除或回滚任何历史 migration。

治理状态继续保持：

- GD-06 = DEFER
- GD-07 = HOLD
- G0 / Design Gate = HOLD
- B1/B2/B3 = NOT AUTHORIZED
- ORM/Alembic = NOT AUTHORIZED
- DDL/DML = NOT AUTHORIZED

## 十一、已知限制

- 数据仅保存在单进程内存中，服务重启后全部丢失。
- `RLock` 只保证单进程并发安全；多实例部署下的跨进程库存原子性和编号唯一性需要未来获得持久化授权后通过数据库事务实现。
- 当前模块延续演示系统边界，不包含真实身份认证、RBAC 审批或细粒度操作权限。
- 物料库存按其绑定计量单位记录，不提供不同计量单位自动换算；这符合本阶段“不混用单位累计库存”的规则。
- 库存预警在查询时动态计算，不生成持久化预警消息或通知。
- 入库冲销用于纠正错误入库并保留历史，不提供物理删除已确认单据的能力。

## 十二、验收结论

本阶段已交付可运行、可操作、可测试的物料管理前后端功能，覆盖授权范围内的 10 类业务能力、12 个页面区域、62 个 API 路由、24 项后端测试和 7 项前端工作区测试。后端和前端本地质量门全部通过；最终验收以远程 GitHub Actions 真实运行结果为准。
