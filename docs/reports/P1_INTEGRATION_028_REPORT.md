# P1-INTEGRATION-028 交付报告：综合实际成本月报与打印导出

## 一、阶段结论

在成本工作台新增**综合实际成本月报**：选择项目与月份后可生成一份包含基本信息、月度成本汇总、
预算执行情况、成本预警、月度成本明细（含冲正、来源已变更、未分配 WBS、日期异常披露）和月度趋势
位置的报告，并可通过浏览器打印（可另存为 PDF）。

本阶段**未新增后端接口，也未修改后端代码**：月报完全由 023—027 已验收的只读接口整合而成，
前端不累计、不重算任何成本金额。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前 HEAD（远程 main） | `835f7f31b518430c7427af9690ebbb01a0edc085` |
| 功能提交 SHA | `ab2d04b6ffc797d9ad4b97102b0ec53cdf16bc29` |
| 报告提交 SHA | `684f8fcdb439105323450dec7025be68fb5bfd4a` |
| 远程 main HEAD（报告回填后） | `62e2103adc60cfc5914cdc0c5d643657179b67cf` |

## 三、修改文件清单

新增：

- `apps/web/src/app/(app)/cost/actual-cost-report-panel.tsx`：综合实际成本月报面板（含打印样式）。
- `apps/web/tests/components/actual-cost-report.test.tsx`：前端专项测试（17 项）。

修改：

- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：在趋势面板之后挂载月报面板。

未修改任何后端文件；未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。

## 四、月报组成与数据来源

| 月报章节 | 数据来源（已验收只读接口） |
| --- | --- |
| 报告基本信息（项目名称 / 编号 / 月份 / 生成时间 / 币种 / 数据范围 / 口径） | `GET /api/v1/projects/{id}`（真实项目记录）、`/actual-costs/monthly-details`（币种、`detail_rule`） |
| 一、月度成本汇总（材料、有效人工费、综合实际成本、原归集、冲正、净额、记录数） | `/actual-costs/monthly-details`（027） |
| 二、预算执行情况（预算总额、项目累计综合实际成本、剩余、执行率、不可比较原因） | `/actual-costs/budget-comparison`（024） |
| 三、成本预警（超预算 / 接近预算 / 未分配 / 来源已变更 / 不可比较原因，含空状态） | `/actual-costs/alerts`（025） |
| 四、材料成本明细（材料、规格、数量、单价、原金额、冲正、净额、施工日志、WBS） | `/actual-costs/monthly-details`（027） |
| 五、人工费明细（支出编号、支出日期、科目、分摊金额、工资来源、WBS） | `/actual-costs/monthly-details`（027） |
| 六、异常与未归属披露（未分配材料 / 人工费、来源已变更人工费、日期缺失或无法追溯） | `/actual-costs/monthly-details`（027） |
| 七、月度趋势位置（查询区间、区间累计说明、当月材料 / 人工费 / 综合） | `/actual-costs/trend?start_month=end_month=月`（026） |

关键口径声明：

- 预算执行情况在报告中明确标注为“项目当前预算汇总状态，不是该月的历史预算快照”。
- 趋势累计明确标注为“查询区间累计，不是项目全生命周期累计”。
- 来源已变更人工费在异常披露中标注“不计入有效成本”。
- 未分配 WBS 的材料与人工费标注“已计入实际成本”。
- 月报生成与打印均为只读操作。

## 五、打印方案

- 使用浏览器打印能力（`window.print()`），支持“另存为 PDF”，未引入任何 PDF / Excel 依赖，
  未实现服务器文件导出。
- 打印样式为面板内 `@media print`：
  - 隐藏导航（`aside` / `nav` / `header` / `footer`）与所有操作控件（`.no-print`）；
  - 打印时只保留月报正文（`main .container > *` 与月报面板内非正文元素均隐藏），
    避免把工作台其他面板一起打印；
  - 表格 `width: 100%`、单元格加边框、`thead { display: table-header-group }` 使跨页表头重复；
  - `tr` / `li` / `section` 使用 `break-inside: avoid`，避免行被不合理截断；
  - `h3` / `h4` 使用 `break-after: avoid`，标题不与内容分离；`@page { margin: 14mm }`。
- “打印月报”按钮在五个接口未全部加载完成前为禁用状态，并提示“月报数据未加载完成，不能打印”；
  加载失败时同样不可打印，避免生成看似完整的报告。

## 六、测试结果

### 本地执行（非 CI）

前端（`apps/web`）：

| 检查 | 结果 |
| --- | --- |
| 本阶段专项 `vitest run tests/components/actual-cost-report.test.tsx` | `17 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `42 files / 574 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | `✓ Compiled successfully`，27/27 静态页 |

前端专项覆盖：报告入口与月份选择（初始不加载）、生成后加载五个数据源、标题含真实项目与月份、
月度成本汇总、预算执行与“当前汇总状态”说明、预算不可比较状态（执行率显示 “—”、无伪造百分比）、
预警展示与空状态、材料明细（含冲正与净额、日志、WBS）、人工费明细、来源已变更不计入有效成本、
未分配 WBS 成本与日期异常披露、趋势区间说明、项目切换清空、月份切换刷新、加载失败与重试、
数据未完成时禁止打印（含加载完成后的打印调用）、成本事件刷新（其他项目事件忽略）。

后端（`apps/api`，本阶段未改后端，仅做回归）：

| 检查 | 结果 |
| --- | --- |
| Ruff `ruff check .` | `All checks passed!` |
| Mypy `mypy app` | `Success: no issues found in 72 source files` |
| 全量 pytest（排除外部依赖用例） | `1238 passed, 1 deselected` |
| 全量 pytest（不排除） | `3 failed, 1238 passed, 14 errors` |

全量不排除时的失败明细（**均为本地外部依赖不可用，与本阶段改动无关**，本阶段未修改任何后端文件）：

- `tests/test_health.py::test_readiness_checks_real_dependencies`：`assert 503 == 200`
- `tests/test_infra_connections.py::test_real_postgresql_select_one`：连接 localhost 失败
- `tests/test_infra_connections.py::test_real_redis_ping_and_roundtrip`：连接 localhost:6390 失败
- `tests/test_b1_database.py` 共 14 项 ERROR：`psycopg` 连接本地 PostgreSQL 超时

排除 `tests/test_b1_database.py`、`tests/test_infra_connections.py` 与上述 readiness 用例后，
`1238 passed`，说明 023—027 的成本模块未被破坏。

### 远程 CI（GitHub Actions 实际运行）

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51737887123` | `ab2d04b` | web-check | success |
| backend-ci | 未触发 | `ab2d04b` | — | 未运行 |

`backend-ci` 的工作流触发条件为路径过滤 `apps/api/**`、`apps/worker/**`、
`.github/workflows/backend.yml`（见 `.github/workflows/backend.yml`）。本阶段功能提交仅包含
`apps/web/**` 变更，因此 backend-ci 未对 `ab2d04b` 运行。最近一次 backend-ci
（`51731098020`，headSha `954571c`）为 success，该提交之后后端代码未再改动。

## 七、数据库与治理边界

- 继续使用 InMemory Repository 与现有只读 API，未连接本地、共享或生产业务数据库。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。
- 未修改 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、测试通过与 CI 全绿均不构成数据库实施授权。
- 未修改 023—027 已验收业务口径，未修改历史成本记录，未生成付款、发票或结算记录。
- 月报生成与打印均为纯前端只读渲染。

## 八、已知限制

1. 打印依赖浏览器原生打印，分页与字体由浏览器决定；未做服务端 PDF 渲染。
2. 报告仅在点击“生成月报”后加载，项目或月份变更后需重新生成；成本事件会自动重新生成已生成的月报。
3. 预算执行情况为项目当前汇总状态，无法还原历史月份的预算快照（024 口径即如此）。
4. 趋势章节查询区间固定为该月（`start_month = end_month = 报告月份`），用于展示当月趋势位置。
5. 明细记录较多时依赖浏览器分页，未做虚拟滚动或摘要折叠。

---

## 附录 A：P1-INTEGRATION-028-FIX-01 打印时标题与基本信息被隐藏

以上第一至第八节为 028 原始交付证据，保持不变；本节记录后续修复。

### A.1 问题

028 打印样式使用了全局隐藏规则：

```css
aside, nav, header, footer, [data-print-hide] { display: none !important; }
```

该规则连带隐藏了 `.report-print-area` 内月报自身的 `header`，导致打印时报告标题、项目名称、
项目编号、报告月份、生成时间、成本币种与统计口径可能一并被隐藏。

### A.2 修复

仅修改 `apps/web/src/app/(app)/cost/actual-cost-report-panel.tsx` 的打印样式：

- 删除全局 `header`、`nav`、`footer` 隐藏规则；
- 应用外层只隐藏 `aside`、`[data-print-hide]`，以及限定到 AppShell 结构的
  `body > header/footer`、`.min-h-screen > header/footer`、`main > header/footer`
  （AppShell 的 Topbar 与 footer 均位于 `.min-h-screen` 子容器内）；
- 显式恢复正文：`.report-print-area header { display: block !important; }` 与
  `.report-print-area header h3/h4/div { display: block; visibility: visible !important; }`；
- 保留“只打印月报正文”（`main .container > *` 隐藏、月报 section 与 `.report-print-area` 恢复）；
- 保留 `thead { display: table-header-group }`、`tr/li/section { break-inside: avoid }` 与 `@page { margin: 14mm }`；
- 打印按钮仍在五个接口全部加载完成前禁用（未改动该逻辑）。

未删除或替换任何报告内容，未复制隐藏内容，未修改成本计算、预算、预警、趋势与月度明细口径，
未修改后端代码、ORM、migration 或数据库。

### A.3 测试补强

`apps/web/tests/components/actual-cost-report.test.tsx` 新增“打印样式回归（FIX-01）”4 项：

1. 打印规则隐藏应用导航（`aside`、`[data-print-hide]`、`.min-h-screen > header/footer`）与操作控件（`.no-print`），
   且不存在裸 `header` 选择器；同时断言 `.report-print-area header` 被显式恢复；
2. 打印布局中保留月报标题、项目名称、项目编号、报告月份、生成时间、成本币种与统计口径；
3. 打印时只显示月报正文（工作台其他面板被排除），且表头跨页重复与行截断保护仍在；
4. 数据未加载完成时打印按钮禁用，且 DOM 中不存在 `.report-print-area`。

**浏览器人工验证边界**：jsdom 不执行真实打印排版，上述测试是对打印 CSS 规则与正文 DOM 的断言，
不代表已在真实浏览器中完成打印/另存 PDF 的视觉验证。实际分页、表头重复与标题呈现仍需在浏览器
“打印预览”中人工确认。

### A.4 本地验证结果（非 CI）

| 检查 | 结果 |
| --- | --- |
| 月报专项 `vitest run tests/components/actual-cost-report.test.tsx` | `21 passed`（原 17 项 + 新增 4 项） |
| 前端全量 `vitest run --no-file-parallelism` | `42 files / 578 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build` | `✓ Compiled successfully`，27/27 静态页 |

本修复未修改后端文件，未重跑后端测试；028 原始交付中的后端回归证据（`1238 passed`、Ruff 通过、
Mypy 通过）仍然有效。

### A.5 远程 CI

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51742632844` | `5769947` | web-check | success |

backend-ci 同样因路径过滤（仅 `apps/web/**` 变更）未对修复提交运行。

### A.6 提交

| 项目 | SHA |
| --- | --- |
| 修复提交 | `57699474449097752c735225650c13904f2d8909` |
| 本附录报告提交 | `a5b608cd4c7ea863b8bdb0982af28baef43672d0` |

### A.7 已知限制

1. 打印样式为 CSS 规则级修复，真实浏览器打印预览与 PDF 输出需人工确认。
2. 打印隐藏依赖 AppShell 现有 DOM 结构（`.min-h-screen` 子容器内的 Topbar 与 footer）；
   若未来布局结构调整，需同步复核这些限定选择器。
