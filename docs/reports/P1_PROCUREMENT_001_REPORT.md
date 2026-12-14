# P1-PROCUREMENT-001 采购管理模块实施报告

## 一、基线与交付信息

| 项目 | 值 |
| --- | --- |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | main |
| 开发基线 | `3474f0a250bc05ad8530e195292844fd87b0d4f6` |
| fetch 核对 | `git fetch origin --prune` 后 `origin/main` == 基线，无他人更新，工作区干净 |
| 最终代码 HEAD | `c9184a24ce659594b53ecb9042b5728575f0a962` |
| 实施报告提交 SHA | 见文末「SHA 回填」 |

提交拆分（按实施顺序）：

1. `884b079` feat(procurement): add in-memory procurement domain and API — 后端领域模型与 InMemory Repository。
2. `a4d4d01` test(procurement): cover supplier, request, quote, order, receipt and ledger rules — 后端 API 与测试。
3. `a9e915f` feat(web): add procurement workspace with supplier, request, inquiry, order, receipt and ledger sections — 前端工作区与 API Client。
4. `c9184a2` test(web): cover procurement workspace flows and API error states — 前端测试与质量修复。

> 说明：第一个提交同时包含领域模型、Repository 与 API 路由；测试在第二个提交补充。所有代码提交已推送至远程 `main`。

## 二、实际功能清单

业务链：采购申请 → 供应商管理 → 询价 → 报价比较 → 采购订单 → 到货登记 → 到货验收 → 采购台账，前后端真实联动。

### 1. 供应商管理
- 新增、编辑、查询、列表，字段：名称、统一社会信用代码（可选）、联系人、电话、地址、供应类别、备注。
- 启用/停用；按名称与统一社会信用代码做重复校验；停用供应商被拦截参与新询价与采购订单。

### 2. 采购申请
- 创建、编辑、查询、列表，关联项目；编号 `PR-YYYYMMDD-NNNN` 自动生成且唯一（锁内取最大序号 +1）。
- 多条明细：物料/服务名称、规格型号、单位、数量、需求日期、技术要求、备注；同名同单位明细不可重复。
- 参考金额来自最近一次已结束询价的有效报价最低含税金额，前端仅作展示，不虚构报价。
- 状态 `draft/submitted/approved/rejected/cancelled`，受状态机约束；仅 `draft/rejected` 可改关键业务内容；状态流转只记录状态与操作时间，不宣称 RBAC 审批能力。

### 3. 询价与报价
- 从已批准且未占用的申请发起，编号 `RFQ-{申请编号}-NN`；一个询价邀请多家有效（启用）供应商。
- 记录标题、报价截止日期、状态与备注；报价按供应商逐项录入：单价、数量、税率（可选）、含税金额、交货周期、报价有效期、备注。
- 报价支持修订并保留完整历史（版本 + 明细快照）；询价结束后生成比价结果。
- 比价按「申请明细 × 供应商」逐项对照单价/数量/含税金额/交货周期/有效期；不同物料或不同计量单位不合并比较（矩阵按 request_line_id 隔离）。
- 系统仅标注最低总价为参考，不自动认定中标；供应商选择由采购订单的 `quote_id` 明确记录。

### 4. 采购订单
- 依据已批准申请 + 已结束询价中的选定报价创建，编号 `PO-YYYYMMDD-NNNN` 自动生成且唯一。
- 记录供应商、项目、来源申请、来源询价、来源报价及版本、订单日期、预计交货日期、明细、金额、备注。
- 明细保留 `request_line_id`/`request_line_no` 来源追溯，不因编辑丢失。
- 状态 `draft/issued/partially_received/received/closed/cancelled`；发出（`issued`）后关键字段受保护；取消前校验是否已有到货记录。
- 编辑仅开放交货日期、备注、供应商等非关键字段并可追溯。

### 5. 到货登记与验收
- 按订单分批登记到货：到货日期、到货数量、送货单号、供应商、备注；支持部分到货与分批到货。
- 验收明细：合格数量、不合格数量、验收结果、问题描述；合格 + 不合格不得超过到货数量；累计验收不得超过订单数量；不合格不计入合格到货。
- 支持退货/拒收记录，不删除原到货记录；保留每次到货、验收与退货历史。
- 按累计合格到货自动更新订单收货状态：全部明细合格到货等于订单数量且所有批次验收完成后才进入 `received`，否则为 `partially_received`。
- 验收失败具备原子性：校验不通过时不写入任何批次或验收记录。

### 6. 采购台账与统计
- 按项目查看申请/询价/订单/到货/验收台账；按供应商、订单状态、日期区间筛选。
- 统计：采购订单总额、已发出订单金额、已到货数量、待到货数量、不合格数量；支持订单维度与供应商维度汇总。
- 所有金额与数量统计由后端从真实业务记录计算（前端不硬编码、不使用 float 累加）。
- 明确区分订单金额、报价金额与实际成本支出；采购订单不自动计入成本模块已确认支出。

## 三、API 清单

统一前缀 `/api/v1/projects/{project_id}/procurement`，统一响应信封 `{ data, request_id, page? }`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/suppliers` | 供应商列表/新增 |
| GET/PATCH | `/suppliers/{supplier_id}` | 供应商详情/编辑 |
| POST | `/suppliers/{supplier_id}/enable`、`/disable` | 启用/停用 |
| GET/POST | `/requests` | 采购申请列表/创建 |
| GET/PATCH | `/requests/{request_id}` | 申请详情/编辑 |
| POST | `/requests/{request_id}/status` | 申请状态流转 |
| GET/POST | `/inquiries` | 询价列表/发起 |
| GET | `/inquiries/{inquiry_id}` | 询价详情 |
| POST | `/inquiries/{inquiry_id}/status` | 询价状态流转 |
| GET | `/inquiries/{inquiry_id}/quotes` | 报价列表 |
| PUT | `/inquiries/{inquiry_id}/quotes/{supplier_id}` | 提交/修订报价 |
| GET | `/inquiries/{inquiry_id}/comparison` | 报价比较结果 |
| GET/POST | `/orders` | 采购订单列表/创建 |
| GET/PATCH | `/orders/{order_id}` | 订单详情/编辑 |
| POST | `/orders/{order_id}/status` | 订单状态流转 |
| GET | `/receipts` | 到货批次列表 |
| POST | `/orders/{order_id}/receipts` | 登记到货批次 |
| POST | `/receipts/{receipt_id}/acceptance` | 到货验收 |
| POST | `/receipts/{receipt_id}/returns` | 退货/拒收记录 |
| GET | `/ledger` | 采购台账与统计 |

API 层负责请求校验、项目范围隔离与统一响应；业务规则与数据校验在 Repository 内完成。

## 四、前端页面清单

工作区路径 `apps/web/src/app/(app)/procurement/`，单一路由 `/procurement`，由 `ProcurementWorkspace` 组织 8 个区域；供应商与台账区域内部自行请求以支持独立筛选。

| 区域 | 组件 | 能力 |
| --- | --- | --- |
| 采购总览 | `overview-section.tsx` | 订单总额、已发出、已到货/待到货、状态计数、成本边界说明 |
| 供应商管理 | `suppliers-section.tsx` | 增改、搜索/状态筛选、启停确认 |
| 采购申请 | `requests-section.tsx` | 增改、明细增删、数量校验、状态确认、详情与状态记录 |
| 询价管理 | `inquiries-section.tsx` | 发起询价、邀请供应商、报价录入与修订、修订历史 |
| 报价比较 | `comparison-panel.tsx` | 多供应商总额对照 + 按明细逐行 × 供应商单价/周期/有效期对照 |
| 采购订单 | `orders-section.tsx` | 创建、筛选、详情、来源追溯、非关键字段编辑、状态确认 |
| 到货与验收 | `receipts-section.tsx` | 分批到货、验收、退货、订单数量/累计到货/合格/待到货展示 |
| 采购台账 | `ledger-section.tsx` | 供应商/状态/日期筛选、订单与供应商维度汇总、统计卡片 |

共享文件：`procurement-workspace.tsx`（数据编排与统一动作错误）、`shared.tsx`（状态映射、金额/数量格式、校验正则）、`types.tsx`（通用类型）、`page.tsx`（路由与 metadata）。

UI 统一复用现有 `Button`/`ConfirmDialog`/`DataTable`/`StatusBadge`/`EmptyState`/`ErrorState`/`LoadingState`，并展示加载中、空状态、错误与重试；内存数据以 `role="note"` 明确提示「服务重启后全部丢失」。

## 五、Repository 内存实现说明

- `apps/api/app/modules/procurement.py` 定义 `ProcurementRepository` Protocol 与 `InMemoryProcurementRepository`；进程内 `dict[project_id, dict[id, Model]]` 存储，读操作返回 `model_copy(deep=True)`，避免外部修改内部状态。
- 数据仅存在于进程内存，服务重启后全部丢失；前端与 API 说明均有明示，不连接任何数据库。
- 金额统一 `Decimal`（保留两位、ROUND_HALF_UP），数量统一 `Decimal`（保留三位）；入参在 `_NormalizedInput` 阶段转为 Decimal，禁止 float 参与累计。
- `RLock` 保护自动编号、状态变更、到货累计等并发敏感操作；失败路径在校验通过前不写任何记录，保证原子性。
- 关键业务记录（状态事件、报价版本、验收、退货、订单变更历史）以追加方式保留，不覆盖、不删除。

## 六、业务规则与状态流转

- 采购申请：`draft → submitted → approved / rejected`；`approved` 仅可取消；`rejected → draft` 可退回编辑；`cancelled` 为终态。仅 `draft/rejected` 可改关键内容。
- 询价：`draft → open → closed / cancelled`；仅可从已批准且未被占用的申请发起；仅启用供应商可受邀报价。
- 报价：按供应商 + 询价维护，修订递增版本并保留历史；仅询价 `open` 时可报价/修订。
- 订单：`draft → issued → partially_received / received → closed`，任意未到货前可 `cancelled`（已有到货则禁止取消）；`issued` 后关键字段受保护。
- 到货状态：`pending → accepted / rejected`；合格 + 不合格 ≤ 到货数量；累计验收 ≤ 订单数量；累计合格到货等于订单数量且全部批次验收完成才进入 `received`。
- 比价：不自动中标，最低总价仅作参考；供应商选择由订单记录 `quote_id` 明确落库。

## 七、测试数量与实际结果

### 后端（`apps/api`，排除未授权数据库实施测试 `tests/test_b1_database.py`）

- `ruff check app tests`：通过（无 error）。
- `mypy app`：通过（无 error）。
- `pytest tests --ignore=tests/test_b1_database.py`：全量通过，其中 `test_procurement.py` 采集 **19 项、全部通过**；项目管理/WBS/进度/成本既有测试无回归。
- Worker 既有测试、Compose 配置校验由 CI 覆盖并通过（见下）。

采购后端 19 项覆盖：供应商新增/重复/停用限制、申请创建编辑提交审批与非法跳转、询价多供应商报价与修订历史、多供应商比价与不同物料隔离、订单创建与编号唯一与状态流转、发出后关键字段保护、分批到货累计与超限拦截、不合格与拒收退货、验收失败无部分更新、收货状态自动更新、台账金额数量统计、项目数据隔离、内存隔离与重启丢失、并发编号唯一。

### 前端（`apps/web`）

- `pnpm --filter web typecheck`：通过（`tsc --noEmit` 无错误）。
- `pnpm --filter web lint`：通过（No ESLint warnings or errors）。
- `pnpm --filter web test`：**12 个测试文件、91 项全部通过**，其中新增 `procurement-workspace.test.tsx` **12 项全部通过**。
- `pnpm --filter web build`：通过（Next.js 14.2.33 生产构建，15/15 静态页生成，`/procurement` 路由产出）。

采购前端 12 项覆盖：总览与内存提示、供应商维护（增改/校验/启停）、申请创建与状态流转、报价录入与修订历史、多供应商比价、订单创建与来源追溯、分批到货与验收/退货、台账筛选统计、空状态、API 失败与重试、项目切换重新拉数。

## 八、GitHub Actions 运行结果

以 GitHub 实际运行为准（推送 `c9184a2` 触发）：

| 工作流 | Run ID | 结论 | Job 结果 |
| --- | --- | --- | --- |
| backend-ci | `49248812916` | success | `api-test` ✓、`worker-test` ✓、`compose-validate` ✓ |
| frontend-ci | `49248812908` | success | `web-check` ✓ |

两个工作流均一次运行通过，无跳过测试、无降低质量门。仅有 Node.js 20 弃用的非阻断注解（由 runner 强制升级到 Node.js 24），不影响结论。

## 九、变更文件清单

后端：
- `apps/api/app/modules/procurement.py`
- `apps/api/app/api/procurement.py`
- `apps/api/app/main.py`
- `apps/api/tests/test_procurement.py`

前端：
- `apps/web/src/lib/api-client.ts`
- `apps/web/src/app/(app)/procurement/page.tsx`
- `apps/web/src/app/(app)/procurement/procurement-workspace.tsx`
- `apps/web/src/app/(app)/procurement/shared.tsx`
- `apps/web/src/app/(app)/procurement/types.tsx`
- `apps/web/src/app/(app)/procurement/overview-section.tsx`
- `apps/web/src/app/(app)/procurement/suppliers-section.tsx`
- `apps/web/src/app/(app)/procurement/requests-section.tsx`
- `apps/web/src/app/(app)/procurement/inquiries-section.tsx`
- `apps/web/src/app/(app)/procurement/comparison-panel.tsx`
- `apps/web/src/app/(app)/procurement/orders-section.tsx`
- `apps/web/src/app/(app)/procurement/receipts-section.tsx`
- `apps/web/src/app/(app)/procurement/ledger-section.tsx`
- `apps/web/tests/components/procurement-workspace.test.tsx`

合计 18 个文件，约 9099 行新增（含测试）。项目管理、WBS 进度、成本模块源码未改动。

## 十、数据库治理边界声明

本阶段严格遵守数据库治理红线，采购模块不构成任何数据库实施授权：

- 未连接本地业务 PostgreSQL，未访问此前创建的九张业务表。
- 未引用未授权 ORM 模型，未新增 SQLAlchemy 业务模型，未新增 Alembic Migration。
- 未执行任何 DDL/DML、迁移、upgrade/downgrade；未修改 RLS、角色或权限；未删除或回滚历史迁移。
- 未将内存 Repository 替换为数据库实现；采购数据仅存于进程内存。

治理状态继续保持：GD-06 = DEFER、GD-07 = HOLD、G0/Design Gate = HOLD、B1/B2/B3 = NOT AUTHORIZED、ORM/Alembic = NOT AUTHORIZED、DDL/DML = NOT AUTHORIZED。

## 十一、已知限制与未完成项

- 进程内存储为阶段性设计：服务重启后采购数据全部丢失；并发锁仅保证单进程内正确，多实例部署下不保证跨进程唯一性（本阶段按单进程 demo 口径交付）。
- 状态流转仅记录状态与操作时间，不含真实身份认证或 RBAC 审批；不宣称具备正式审批能力。
- 到货批次列表只展示逐行到货明细，批次汇总统一由后端台账统计提供，前端不自行用 float 累加金额或数量。
- 采购订单与报价金额均为采购口径，不等同于实际成本支出，不会自动进入成本模块的已确认支出；成本入账仍需由成本流程显式处理。
- 比价仅给出对照与最低价参考，供应商选择需由业务人员在创建订单时明确选定报价，系统不自动判标。

## 十二、SHA 回填

- 最终代码 HEAD（最后一个代码提交）：`c9184a24ce659594b53ecb9042b5728575f0a962`
- 实施报告主体提交 SHA：`dd59810f0ef140472afd7d7a3602525ed5c86f3f`
- SHA 回填提交：本次回填提交自身的 SHA 无法写入其自身内容，以推送后远程 `main` 的 `git log` 核验为准。

## 十三、P1-PROCUREMENT-FIX-01 修复记录

### 13.1 基线与范围

- 修复基线：`git fetch origin --prune` 后 `origin/main` == `4d8040248ec2fd6de3fa35df91cd6e5896bc6bca`，工作区干净，无他人更新。
- 仅修复含税金额口径、到货登记与验收分离、完整批次验收三项问题；未重做采购模块，未修改已验收的项目管理/WBS/成本模块。
- 数据库治理红线和治理状态保持不变（见第十节）。

### 13.2 含税金额口径修复

- `unit_price` 统一定义为不含税单价，`tax_rate` 为百分比；缺税率按 0% 处理。
- 新增统一金额计算：单条含税金额 = `unit_price × quantity × (1 + tax_rate / 100)`，每条以 `ROUND_HALF_UP` 独立舍入到分；总金额累加已舍入明细，禁止先汇总再舍入。
- 报价、比价、采购订单、采购台账统一使用同一含税金额；订单单价与税率强制继承选定报价版本，传入不一致的订单税率或单价直接拒绝。
- 报价修订仍以深拷贝保留历史金额与税率快照，修改报价不改写旧版本金额。

### 13.3 到货登记与验收分离修复

- 登记接口拒绝携带非零 `accepted_quantity` / `rejected_quantity`；新批次合格与不合格数量均为 0，状态固定 `pending`。
- 到货登记只增加订单合格到货前的数量并累计到货；`accepted_quantity` / `rejected_quantity` 仅由验收接口更新。
- `pending_quantity` 语义统一为“已到货但待验收”数量：登记时增加，完整验收时减少；订单 `received` 需全部明细到齐、全部批次验收完成且合格数量等于订单数量。
- 前端登记表单仅录入到货数量、送货单号、日期和备注，登记后显示待验收批次；验收表单逐条展示待验收数量并要求合格与不合格合计严格相等。

### 13.4 完整批次验收修复

- 验收请求必须覆盖当前批次全部明细，不允许遗漏或重复；每条明细必须属于当前批次和订单。
- 每条明细强制 `accepted_quantity + rejected_quantity = received_quantity`，小于或大于实际到货数量均拒绝。
- 所有校验在写入前完成；任一明细失败不更新订单、批次、验收历史或状态。
- 完整验收后批次才结束；全部不合格保留拒收结果但不计入合格到货，订单不错误进入 `received`。重复验收被拒绝且不重复累计。

### 13.5 修复后质量结果（本地实测）

- 后端 `ruff check app tests`：通过；`mypy app`：通过。
- 后端 `pytest tests/test_procurement.py -p no:logging -q -o addopts=""`：**24 项全部通过**。
- 后端 `pytest tests --ignore=tests/test_b1_database.py -p no:logging -q -o addopts=""`：**154 项全部通过**，采购模块完整回归，项目管理/WBS/进度/成本模块无回归。
- 前端 `pnpm --filter web typecheck`、`pnpm --filter web lint`：通过。
- 前端 `pnpm --filter web test -- --run`：**12 个测试文件、91 项全部通过**，采购工作区 12 项包含登记/验收分离、覆盖校验、失败保留表单与重试。
- 前端 `pnpm --filter web build`：通过（Next.js 14.2.33，15/15 静态页生成）。首次构建遇到本地陈旧 `.next/standalone` 权限缓存，清理构建缓存后重跑成功；未改源码规避质量门。

### 13.6 本次变更文件

后端：
- `apps/api/app/modules/procurement.py`
- `apps/api/tests/test_procurement.py`

前端：
- `apps/web/src/lib/api-client.ts`
- `apps/web/src/app/(app)/procurement/receipts-section.tsx`
- `apps/web/tests/components/procurement-workspace.test.tsx`

报告：
- `docs/reports/P1_PROCUREMENT_001_REPORT.md`（本文件追加修复记录，未新建重复报告）

治理状态仍为：GD-06 = DEFER、GD-07 = HOLD、G0/Design Gate = HOLD、B1/B2/B3 = NOT AUTHORIZED、ORM/Alembic = NOT AUTHORIZED、DDL/DML = NOT AUTHORIZED。

### 13.7 交付回填

- 修复代码 HEAD：`3423d2fd69169518f476be01b1ecd2cf0f96ee02`（提交 `3423d2f`，已推送远程 `main`；推送后 `origin/main` 与该 SHA 一致）。
- 报告回填提交：本文件回填自身的 SHA 无法写入其自身内容，以推送后远程 `main` 的 `git log` 为准。
- GitHub Actions 由修复代码 HEAD `3423d2f` 触发，两个工作流均一次运行通过：

| 工作流 | Run ID | 结论 | Job 结果 |
| --- | --- | --- | --- |
| backend-ci | `49254355972` | success | `api-test` ✓、`worker-test` ✓、`compose-validate` ✓ |
| frontend-ci | `49254356282` | success | `web-check` ✓ |

- 两个工作流的全部 Job 均为成功；未跳过测试、未降低质量门。仅有 GitHub runner 强制升级 Node.js 20 到 Node.js 24 的非阻断弃用注解，不影响 CI 结论。
