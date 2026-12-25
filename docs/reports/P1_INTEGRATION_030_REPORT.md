# P1-INTEGRATION-030 交付报告：月度成本对比明细穿透

## 一、阶段结论

月度成本对比表每月新增“查看明细”操作，展开后直接展示该月 027 月度成本明细接口返回的材料成本、
有效人工费、来源已变更人工费、未分配 WBS 与日期异常记录，并提供明细汇总与趋势口径核对。

本阶段仅修改前端：未修改后端、026 趋势计算、027 明细接口、材料归集与冲正、人工费有效性判断、
预算与预警口径，未新增 ORM、migration 或数据库变更。

## 二、基线与提交

| 项目 | SHA |
| --- | --- |
| 实施前 main SHA | `c7960bb5f7ee1265b40bd3066deba792ecf00e3b` |
| 功能提交 SHA | `4e72bf3eda52d753ed99542e02601d2955c93518` |
| 报告提交 SHA | `ce37b551f57b99f8a9b2894787eb66a9de9a877c` |

## 三、修改文件

| 文件 | 变更 |
| --- | --- |
| `apps/web/src/app/(app)/cost/actual-cost-month-detail.tsx` | 新增：单月明细穿透组件 |
| `apps/web/src/app/(app)/cost/actual-cost-comparison-panel.tsx` | 修改：表格新增“明细”操作列与展开行、展开状态与面板级明细缓存 |
| `apps/web/tests/components/actual-cost-comparison.test.tsx` | 修改：新增 12 项明细穿透回归测试 |

`apps/web/src/lib/api-client.ts` **未修改**：027 响应类型已包含本阶段所需全部字段。

## 四、明细接口真实字段与展示映射

### 材料明细 `material_details[]`（`MonthlyMaterialDetail`）

| 接口字段 | 展示位置 |
| --- | --- |
| `material_name`、`specification`、`material_code` | 材料列 |
| `quantity`、`unit`、`unit_price` | 材料列副行（数量 单位 × 单价） |
| `source` | 材料列副行“归集 …” |
| `log_date` | 业务日期 |
| `log_no` | 施工日志 |
| `amount` | 原归集金额 |
| `reversed_amount`、`reversal_ids`、`reversal_reasons` | 冲正金额（标注“部分冲正 / 全额冲正”）与冲正关联 |
| `net_amount` | 净额 |
| `wbs_task_code`、`wbs_task_name`、`wbs_allocated` | WBS 归属（未分配显示“未分配 WBS”） |

### 人工费明细 `labor_details[]`（`MonthlyLaborDetail`）

| 接口字段 | 展示位置 |
| --- | --- |
| `expense_code`、`expense_name` | 支出编号、支出名称 |
| `spent_on` | 支出日期 |
| `amount` | 金额 |
| `subject_code`、`subject_name` | 科目 |
| `wage_code` | 工资来源 |
| `wbs_task_code`、`wbs_task_name`、`wbs_allocated` | WBS 归属 |
| `counted`、`source_changed` | 来源状态 |

### 异常记录

| 接口字段 | 展示 |
| --- | --- |
| `source_changed_labor_details[]`（含 `source_changed_reason`） | 单独区块，醒目标注“不计入有效人工费”，保留记录供追溯；不进入有效人工费表 |
| `unallocated_material_total`、`unallocated_labor_total` | 未分配 WBS 披露，说明仍计入项目实际成本 |
| `date_issues[]`（`cost_type`、`record_id`、`source_id`、`amount`、`wbs_task_id`、`reason`） | 日期异常记录，说明未计入任何月份 |

### 汇总与核对

| 接口字段 | 展示 |
| --- | --- |
| `material_record_count`、`material_original_total`、`material_reversal_total`、`material_reversal_count`、`material_total` | 材料汇总 |
| `labor_record_count`、`labor_total` | 有效人工费汇总 |
| `actual_cost_total`、`currency` | 综合实际成本与币种 |
| `trend_material_cost`、`trend_labor_cost`、`trend_actual_cost`、`trend_consistent` | 与 026 趋势当月金额核对，不一致只披露不调整 |
| `detail_rule` | 接口口径说明 |

接口未返回的字段一律不显示，未推断或补算任何来源关系与金额。

## 五、展开、缓存、重试与项目切换机制

- **展开/收起**：表格新增“明细”列，按钮 `aria-label` 为“查看 {月} 明细 / 收起 {月} 明细”，
  使用 `aria-expanded`；展开行 `colSpan=8` 渲染 `ActualCostMonthDetail`，多月可独立展开。
  原有金额、环比、趋势与变化贡献计算未改动。
- **按需请求**：未展开不请求；首次展开才调用 `getActualCostMonthlyDetails(projectId, month)`。
- **缓存**：面板以 `useRef<Map<"projectId|month", details>>` 持有缓存，收起后再展开、同项目多月均不重复请求。
- **重试**：失败显示错误与“重试 {月} 明细”按钮，仅删除该月缓存并只重新请求该月。
- **项目切换**：`projectId` 变化时清空展开状态、结果状态与明细缓存；明细组件按
  `state.projectId === projectId && state.month === month` 过滤渲染，旧项目迟到响应不会被展示。
- **重新生成分析 / 刷新 / 成本事件**：重新提交区间时清空明细缓存，避免跨区间复用旧明细。
- **空状态**：接口成功但材料、人工费、来源已变更与日期异常均为空时显示真实空状态。

## 六、测试与静态检查（本地执行，非 CI）

| 检查 | 结果 |
| --- | --- |
| 对比专项 `vitest run tests/components/actual-cost-comparison.test.tsx` | `34 passed`（029 原有 22 项 + 新增 12 项） |
| 月报专项 `vitest run tests/components/actual-cost-report.test.tsx` | `21 passed`（共享组件未受影响） |
| 前端全量 `vitest run --no-file-parallelism` | `43 files / 612 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build` | `✓ Compiled successfully`，27/27 静态页 |

新增 12 项回归测试覆盖：点击后按对应月份请求、展开与收起及多月独立展开、材料明细（含来源、冲正与净额、
WBS、冲正单号与原因）、人工费明细、来源已变更不计入有效人工费、未分配 WBS 与日期异常披露、
明细为空状态、失败与单月重试、已加载月份不重复请求、项目切换清空、快速切换项目时旧响应不污染、
汇总核对披露趋势口径。029 的空月份状态回归测试全部保留并通过。

测试数据使用 `MonthlyMaterialDetail`、`MonthlyLaborDetail`、`MonthlyDetailIssue` 的真实字段结构。

**已知的本地偶发**：全量首轮运行时 `tests/components/changes-workspace.test.tsx > 渲染 12 个分区并默认展示变更总览`
曾报 `Unable to find ... role "tabpanel"`；该用例不在本阶段改动范围，单独运行 17 项全部通过，
复跑全量后 612 项全部通过。该用例与 029-FIX-01 的 CI attempt 1 失败为同一用例，属既有偶发不稳定。

## 七、CI（GitHub Actions 实际运行）

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| frontend-ci | `51762937580` | `4e72bf3` | web-check | success |

backend-ci 触发条件为路径过滤 `apps/api/**`、`apps/worker/**`、`.github/workflows/backend.yml`，
本阶段仅变更 `apps/web/**`，因此未对 `4e72bf3` 运行。

## 八、未实现事项与真实限制

1. 明细只展示 027 已返回字段：材料用量记录、库存出库等更深层单据仅以接口返回的 ID 呈现，未再穿透。
2. 汇总核对只使用 027 自带的 `trend_*` 与 `trend_consistent`，不自行重算；接口未提供的核对项显示“现有接口未提供”。
3. 缓存粒度为“项目 + 月份”，重新生成分析时整体清空，无按月份保留的增量缓存。
4. 明细未提供导出或打印（月报打印为 028 独立功能）。
5. 明细列表未做虚拟滚动，记录较多时依赖浏览器滚动。

## 九、数据库与治理边界

- 仅前端展示层改动，继续使用 InMemory Repository 与现有只读 API。
- 未连接本地、共享或生产业务数据库；未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。
- 未修改 023—029 已验收成本计算口径，未修改历史成本记录。
- 未修改 GD-06、GD-07、G0、B1/B2/B3 治理状态；CI 全绿不构成数据库实施授权。
- 未生成付款、发票、结算记录，未伪造授权或审批记录。
