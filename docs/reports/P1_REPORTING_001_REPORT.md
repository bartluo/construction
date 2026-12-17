# P1-REPORTING-001 项目综合报表与经营驾驶舱交付报告

## 1. 实施基线

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `f47d5009c293d607caf87a412799412e6d36429b` |
| 基线核对方式 | `git fetch origin --prune` 后比对本地 HEAD 与 `origin/main`，两者一致且工作区干净 |
| 功能提交 | `6d0f341`（`feat(reports): add project comprehensive report and operations cockpit`） |
| 报告提交 | 本次提交（`docs/reports/P1_REPORTING_001_REPORT.md`） |

基线核对时远程无更新；功能提交与推送均为快进，未覆盖任何他人提交，未回退或重写任何已验收模块。

## 2. 功能提交

`feat(reports): add project comprehensive report and operations cockpit`

提交说明明确声明：所有统计由后端 `ReportingService` 基于真实 InMemory 上游业务数据做**只读聚合**，禁止静态模拟数字；缺失指标显式标注 `暂无数据 / 未接入 / 无法计算`，不得用 `0` 冒充；金额使用 `Decimal` + `ROUND_HALF_UP`；严格项目隔离；不修改上游、不绕过状态机；跨模块查询局部降级。

提交内容：
- 后端：独立 reporting 领域模型、`ReportingRepository` Protocol + `InMemoryReportingRepository` + `AppStateReportingRepository`、`ReportingService` 聚合服务、FastAPI 路由、项目只读 lookup 集成、专项测试。
- 前端：`/reports` 路由、14 个业务分区、统一 API Client、菜单入口、组件测试。
- 未新增 ORM、Alembic 迁移、DDL、DML；未连接业务 PostgreSQL；未执行任何真实支付。

## 3. 文件变更

| 文件 | 变更 | 行数 |
| --- | --- | --- |
| `apps/api/app/modules/reporting.py` | 新增 | +2019 |
| `apps/api/app/api/reporting.py` | 新增 | +84 |
| `apps/api/app/main.py` | 修改（挂载 reporting 路由） | +2 |
| `apps/api/tests/test_reporting.py` | 新增 | +352 |
| `apps/web/src/lib/reporting-api.ts` | 新增 | +119 |
| `apps/web/src/app/(app)/reports/sections.tsx` | 新增 | +271 |
| `apps/web/src/app/(app)/reports/reports-workspace.tsx` | 新增 | +320 |
| `apps/web/src/app/(app)/reports/page.tsx` | 新增 | +22 |
| `apps/web/src/lib/navigation/menu.ts` | 修改（`/reports` 菜单） | +6 |
| `apps/web/tests/components/reports-workspace.test.tsx` | 新增 | +230 |

合计 10 个文件，+3425 / -0 行。报告文件单独提交，不计入功能提交。

## 4. API

路由前缀：`/api/v1/projects/{project_id}/reports`，统一使用现有 `result()` 响应信封与异常映射（`NotFoundError`→404、请求校验→422）。

### 4.1 分区清单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `` | 返回 14 个业务分区元数据（key + title），需项目存在 |
| GET | `/{section}` | 返回指定分区聚合结果（`SectionReport`），支持 `date_from` / `date_to` 时间筛选 |

### 4.2 14 个业务分区

`dashboard`（经营驾驶舱）、`progress`（进度）、`cost`（成本）、`procurement`（采购）、`materials`（物料）、`quality`（质量）、`safety`（安全）、`equipment`（设备）、`labor`（劳务）、`contracts`（合同履约）、`changes`（变更与签证）、`settlements`（计量结算）、`documents`（资料归档）、`alerts`（风险预警中心）。

## 5. 关键治理实现

### 5.1 数据真实性

- 全部指标来自各业务模块真实 Repository 的只读聚合方法（`wbs.summary`、`cost.analysis`、`procurement.ledger`、`quality.statistics`、`safety.statistics`、`equipment.overview`、`labor.overview`、`subcontract.statistics`、`change.statistics`、`settlement.statistics`、`document.statistics` 等）。
- 金额一律经 `_money()` 用 `Decimal` + `ROUND_HALF_UP` 量化为两位字符串；`Decimal('100.005')` 量化为 `100.01`。

### 5.2 缺失与降级

- 缺失指标：`_money(None)` / 空字段返回 `"暂无数据"`，对应指标 `status=no_data`；不允许 `0` 冒充（`test_no_data_marked_not_zero` 断言不得为 `"无法计算"`，且 `暂无数据` 必须 `status=no_data`）。
- 物料库存金额：上游 `materials.overview` 无库存金额字段，明确置 `None` 并以 `no_data` 标注 `"暂无数据"`。
- 跨模块降级：`_call()` 捕获异常并记录 `degraded_modules` + `note`，`status=partial`，其余模块不受影响。

### 5.3 状态机与口径

- 成本：仅 `status=confirmed` 计入正式成本，`draft` 进 `unconfirmed`，`cancelled` 不计。
- 变更：仅 `approved/implemented/archived` 计入批准变更；`approved_net_amount` 仅在批准后按 `net_amount` 累计，费用测算未批准不计数（`test_change_unapproved_not_counted`）。
- 计量：仅 `confirmed` 计入确认金额；批准结算 `approved`。
- 结算：支付申请与人工登记支付严格分离，人工登记支付 `paid_amount` 标注"非银行实际到账"。
- 采购：逾期订单派生条件为 `expected_on<today` 且状态非 `received/completed/closed/cancelled/rejected`；空台账金额兜底 `"0.00"` 而非 `"暂无数据"`（`test_procurement_no_double_count`）。

### 5.4 预警去重与可追溯

`RiskAlert` 携带 `dedupe_key`（模块 + 类别 + 记录 ID）去重，含 `module/module_label/source/category/level/occurred_at/handling_status/link/detail`，`link` 指向对应业务 API 明细，可追溯（`test_alerts_dedupe_and_source`）。

### 5.5 隔离与一致性

- 严格项目隔离：所有查询以 `project_id` 过滤，跨项目不串数据（`test_project_isolation`）。
- 重复查询一致：忽略生成时间戳后业务指标一致（`test_repeat_query_consistent`）。

## 6. 后端专项测试

`apps/api/tests/test_reporting.py` 覆盖 16 个场景，全部通过：

`list_sections`（14 分区）、`dashboard_basic`、`project_isolation`、`missing_project`（404）、`no_data_marked_not_zero`、`unknown_section`、`cost_draft_not_counted`、`decimal_precision`、`period_filter`、`change_unapproved_not_counted`、`measurement_unconfirmed`、`settlement_status_separation`、`procurement_no_double_count`、`alerts_dedupe_and_source`、`repeat_query_consistent`、`dashboard_contains_sections`。

运行环境：`APP_ENV=test`，使用 `TestClient` 直连 InMemory 存储，不依赖外部 PostgreSQL/Redis。

## 7. 前端验证

- `/reports` 页面：项目切换、时间筛选（date_from/date_to）、模块筛选、风险等级筛选、点击指标查看来源明细、图表/列表联动、空态、失败重试、口径说明、响应式栅格。
- `reports-workspace.test.tsx` Vitest 6 个用例全部通过：14 分区 tab、点击指标来源明细、项目切换重载、时间筛选重载、加载失败错误与重试、风险预警分区模块与等级筛选。

## 8. 验证与质量门禁

| 检查 | 结果 |
| --- | --- |
| 后端 reporting 专项 pytest | 16/16 通过 |
| 后端全量 pytest | 功能测试通过；仅 `test_health::test_readiness_checks_real_dependencies`、`test_infra_connections::test_real_postgresql_select_one`、`test_infra_connections::test_real_redis_ping_and_roundtrip`、`test_b1_database` 两项因本机未启动 PostgreSQL(:5442)/Redis(:6390) 而失败——属基础设施连通性测试，非本次功能引入，CI 容器内具备依赖会通过 |
| Ruff | 通过 |
| Mypy | 通过 |
| 前端 Vitest | 6/6 通过 |
| ESLint（next lint） | 无警告无错误 |
| TypeScript（tsc --noEmit） | 通过 |
| Next.js Build | 通过（`/reports` 生成） |

## 9. CI 状态

功能提交 `6d0f341` 推送后，GitHub Actions 两个 workflow 均已启动并核实：

| Workflow | 运行 ID | 结论 |
| --- | --- | --- |
| `backend-ci` | 50038518441 | **success**（3m0s） |
| `frontend-ci` | 50038518779 | **success**（1m41s） |

CI 已启动并核实通过，无虚报。

## 10. 治理合规

- 未执行任何 ORM / Alembic 迁移 / DDL / DML。
- 未连接业务 PostgreSQL（`DATABASE_URL` 仅用于测试连通性场景，本功能全量走 InMemory 只读聚合）。
- 未执行任何真实支付或资金操作。
- 未修改任何上游业务模块；报告为只读聚合，不绕过任何状态机。
- 治理项：GD-06 DEFER、GD-07 HOLD、G0 HOLD、B1/B2/B3 未授权，均未触碰。

## 11. 交付物

- 后端：`reporting.py`（模块 + 服务 + Repository）、`api/reporting.py`、路由注册。
- 前端：`/reports` 页面、`reporting-api.ts`、`sections.tsx`、`reports-workspace.tsx`、菜单项。
- 测试：后端专项 16 项、前端组件 6 项。

---

## 12. FIX-01 修复实施

### 12.1 问题与根因

初版功能存在三类真实缺陷，均已在 FIX-01 修复：

1. **数据缺失冒充真实零值**：`reporting.py` 多个分区在查询失败 / 上游未接入 / 字段缺失时，用 `ZERO` 或 `len(items or [])` 将未知状态转成 `0` / `0.00`，无法区分"未接入 / 降级"与"真实零记录"。
2. **前端请求竞争**：`reports-workspace.tsx` 仅用 `inflight` Set 按 section key 标记请求；日期 / 项目 / 刷新快速变化时，旧请求晚返回会覆盖新结果，且旧请求完成时会误清新请求的 loading。
3. **项目隔离测试薄弱**：原 `test_project_isolation` 直接构造 Repository 内部数据，无真实业务数据支撑。

### 12.2 数据缺失与真实零值的最终处理口径

| 场景 | 处理 |
| --- | --- |
| 上游未接入 | 标记 `no_data`（显示"未接入 / 暂无数据"），不得显示 `0` |
| 上游查询异常 | 标记 `degraded`，模块记入 `SectionReport.degraded_modules`，note 记录原因 |
| 上游字段缺失 | 不转 `0`，视为 `None` → `no_data` |
| 查询成功、真实 0 条 | 允许返回 `0`（数量）/ `0.00`（金额） |
| 查询成功、真实 0 金额 | 允许返回 `0.00` |

新增 `ReportingService._degraded(report, module)` 与 `_metric_failed(report, module, value)` 统一降级判定；`_add_metric` 改为仅在 `status == "available"` 时因 `value is None` 置 `no_data`，显式 `degraded` 状态保持不变；`_finalize` 依据 `degraded_modules` 置 `status = partial`，保持一致。

采购模块重点修复：金额改用 `totals.order_total` / `totals.received_order_total`（原误用不存在的 `order_amount` / `received_amount`），未到货金额 = 原始 `Decimal` 差值；数量从 `totals` 读取（原误从 `data` 读取）；逾期订单、供应商 / 订单明细改用真实字段，失败时置 `None`。物料单据数、成本超支 / 合同超支计数、设备 / 劳务 / 合同 / 变更 / 结算金额同样在失败或缺失时置 `None`，不再冒充零值。未修改任何上游模块业务口径与状态机。

### 12.3 前端请求一致性修复方式

`reports-workspace.tsx` 用 **请求序号 `requestSeq`（useRef）+ `AbortController`** 取代 `inflight` Set：

- 每次 `loadSection` 递增序号并 abort 上一请求；结果回调先校验 `seq === requestSeq.current`，不匹配则丢弃（旧请求不覆盖新结果）。
- `.finally` 仅在序号仍为最新时清除 loading，避免旧请求误清新请求的 loading。
- 切换项目时递增序号、abort 并清空报表 / 筛选 / 错误。
- 移除"刷新报表"按钮的 `disabled={loading}`，支持刷新期间再次刷新。
- `reporting-api.ts` 的 `ReportQuery` 增加 `signal`，`getReportingSection` 透传 AbortSignal。

### 12.4 新增测试及结果

**后端 `tests/test_reporting.py`（真实 FastAPI TestClient）**：
`test_procurement_not_connected_not_zero`（未接入不显示 0.00）、`test_procurement_query_error_not_zero`（查询异常金额 / 数量不冒充零值）、`test_procurement_empty_ledger_zero`（空台账真实 0.00）、`test_materials_failure_not_zero`（物料失败单据数不转 0）、`test_module_failure_isolated`（单模块降级不影响他模块）、`test_section_status_and_degraded_consistent`（`status` 与 `degraded_modules` 一致）、`test_missing_metric_status_value_note_consistent`（缺失指标三字段一致）、`test_project_isolation`（FIX-01-D 强化，真实业务数据）。

**前端 `tests/components/reports-workspace.test.tsx`（可控 Promise）**：
日期快速修改旧请求不覆盖新结果、项目快速切换旧项目不显示在新项目、刷新期间再次刷新最终显示最新、请求失败后重试可恢复。

### 12.5 项目隔离测试（FIX-01-D）

`test_project_isolation`：通过真实业务 API 分别在项目 A、B 创建**不同金额**的成本预算 / 支出（`POST /cost/budgets`、`POST /cost/expenses`），再分别读取 A、B 的成本报表，验证 A 的金额只出现在 A 报表、B 的金额只出现在 B 报表。不再直接修改 Repository 内部数据构造。

### 12.6 本地全量验证结果

| 工具 | 结果 |
| --- | --- |
| 后端 reporting 专项 pytest | 22 项通过 |
| 后端全量 pytest | 通过 |
| Ruff（`app` `tests`） | All checks passed |
| Mypy（`app`，54 源文件） | Success, no issues |
| 前端 reports-workspace 专项 Vitest | 10 项通过 |
| 前端全量 Vitest | 268 项通过（24 文件） |
| ESLint（next lint） | No warnings or errors |
| TypeScript（tsc --noEmit） | 通过 |
| Next.js production build | 成功 |

### 12.7 GitHub Actions 核实

| Workflow | 运行 ID | 结论 |
| --- | --- | --- |
| `backend-ci` | 50045565815 | **success**：`api-test`（3m4s）、`compose-validate`（13s）、`worker-test`（28s）均 ✓ |
| `frontend-ci` | 50045565584 | **success**：`web-check`（1m14s）✓ |

两条 CI 均已通过 `gh run view` 核实实际 Job 结果，无虚报。

### 12.8 提交与最新 HEAD

- 功能修复提交：`133f946`（`fix(reporting): 区分数据缺失与真实零值并修复前端报表请求竞争`）
- 推送：`4edcf2c..133f946  main -> main`（快进，未覆盖他人提交）
- 最新 HEAD：`133f94612cb0f50f0f55f04c8218a6aee7088879`（`origin/main` 与本地一致）
- 本报告单独提交（本次提交）。

### 12.9 未解决事项

无。FIX-01 四项修复目标（A 数据缺失不冒充零值、B 降级专项测试、C 前端请求一致性、D 项目隔离真实数据）均已落地，交付标准 1–7 全部满足。

