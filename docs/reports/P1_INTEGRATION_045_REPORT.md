# P1-INTEGRATION-045 交付报告：WBS 综合实际成本明细穿透与跨来源核对

> 本报告只记录本次实际实施内容与实测结果，不代表验收结论。

## 一、功能范围

在既有 WBS 实际成本综合树（P1-INTEGRATION-023 / 043 / 044）之上补齐**节点综合实际成本明细穿透**：

| 能力 | 实现位置 | 说明 |
| --- | --- | --- |
| 节点穿透明细服务 | `apps/api/app/modules/actual_cost.py` `ActualCostService.node_breakdown` | 复用 `wbs_tree` 同一套统计口径，不重复计算，不修改任何原始记录 |
| 穿透明细 API | `apps/api/app/api/actual_cost.py` `GET /projects/{project_id}/actual-costs/wbs-tree/nodes/{task_id}/breakdown` | 只读，无写入入口 |
| 统一明细行模型 | `WbsCostBreakdownLine` | 每条含成本类型、业务日期、来源编号、来源名称/摘要、金额、有效状态、来源记录标识及来源自身凭据字段 |
| 金额核对 | `WbsCostBreakdownTotals` | 材料 / 人工 / 专业分包直接合计、节点直接实际成本合计、后代三类与后代合计、`direct_balanced` |
| 来源可用性 | `WbsCostSourceStatus` | 按来源标注可用性与不可用原因，不以 0 元冒充核对成功 |
| 前端穿透面板 | `apps/web/src/app/(app)/cost/wbs-cost-breakdown-panel.tsx` | 分类筛选、按业务日期排序、加载 / 空 / 失败 / 部分来源不可用状态、防重复请求 |
| 前端接入 | `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx` | 树中选中节点后展示穿透面板，沿用现有弹层与表格规范 |

### 口径与边界

* 材料费：归集净额（归集 − 冲正），冲正后行状态为 `reversed`，按净额计入，不重复累计原金额与冲正金额。
* 人工费：`source_changed=false` 的有效分摊计入；`source_changed=true` 保留在明细中但 `counted=false`，不计入任何有效金额。
* 专业分包费：仅已确认支出（`subject_type=="subcontract"` 且 `status=="confirmed"`）且存在用户显式 WBS 归集记录的支出计入，金额取支出当前金额（更正后金额）；不做推断、不自动分摊。
* 父节点直接明细只包含本节点自身记录；后代成本通过 `descendants` 与 `totals.descendant_*` 单独展示，不并入直接明细，也不重复计入项目总额。
* 项目级未分配成本（材料 / 人工 / 专业分包）不出现在任何节点明细中，仅在项目级金额中展示。
* 只读：查询不创建、不修改、不删除任何业务记录，不改变状态。
* 单一来源不可用时：明细行构造阶段失败会在 `sources` 中标记 `available=false` 并给出原因，其余来源照常返回，且 `direct_balanced=false`；整体读取失败返回 503 并给出具体不可用来源名称。

## 二、API 契约

```
GET /api/v1/projects/{project_id}/actual-costs/wbs-tree/nodes/{task_id}/breakdown
```

响应（`result()` 包裹，含 `request_id`）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `project_id` / `wbs_task_id` / `wbs_task_code` / `wbs_task_name` / `parent_id` / `level` | str / int | 节点信息 |
| `totals.direct_material_cost` / `direct_labor_cost` / `direct_subcontract_cost` / `direct_actual_cost` | decimal | 节点直接成本核对金额 |
| `totals.descendant_*` | decimal | 后代汇总，单独展示，不混入直接成本 |
| `totals.total_*` | decimal | 含下级合计 |
| `totals.direct_line_count` / `direct_balanced` | int / bool | 直接明细行数与核对是否成立（要求三类来源可用且明细金额之和等于直接合计） |
| `lines[]` | array | 统一明细行：`category`、`category_label`、`business_date`、`source_code`、`source_name`、`amount`、`valid_status`、`valid_status_label`、`counted`、`source_record_id`，以及各来源自身凭据字段（`material_allocation_id`、`material_log_no`、`material_reversed_amount`、`labor_allocation_id`、`labor_wage_id`、`labor_conversion_id`、`subcontract_allocation_record_id`、`subcontract_expense_id`、`subcontract_operation`）与 `note` |
| `sources[]` | array | 每类来源的 `available`、`reason`、`line_count` |
| `descendants[]` | array | 后代节点（含其自身直接 / 后代 / 合计金额） |
| `project_material_cost` / `project_labor_cost` / `project_subcontract_cost` / `project_actual_cost` | decimal | 项目综合实际成本 |
| `project_wbs_allocated_cost` / `project_wbs_unallocated_cost` / `project_consistent` | decimal / bool | 项目级已分配、未分配与守恒核对 |
| `rule` / `boundary` | str | 口径与边界说明 |

错误：

* 节点不存在或不属于当前项目 → `404 NOT_FOUND`，消息「WBS 任务不存在或不属于当前项目」。
* 成本来源读取失败 → `503 DEPENDENCY_UNAVAILABLE`，消息包含具体不可用来源名称与原因。

## 三、前端交互

* 在 WBS 成本树中点击节点名称（`aria-label="查看综合成本明细 {code}"`）打开明细，其中包含新增的**节点成本穿透**面板。
* 穿透面板展示：三类直接成本合计、节点直接实际成本合计、后代成本（单独标注“不计入直接”）、项目已分配 / 未分配 / 综合实际成本与核对状态。
* 支持按成本类型筛选（全部 / 材料费 / 人工费 / 专业分包费）与按业务日期升序 / 降序排序（同日按来源编号）。
* 切换项目或节点时立即清空旧结果，并通过请求序号丢弃迟到的旧响应，防止串项目、串节点。
* 加载、空数据、请求失败（可重试）、部分来源不可用均有明确状态；重复点击刷新不会重复累计结果。
* 沿用现有 `Button` / `DataTable` / `StatusBadge` 规范，未新增无关页面。

## 四、测试用例与实际结果

### 后端（真实 `create_app()` + `TestClient`）

新增 `apps/api/tests/test_actual_cost_wbs_breakdown_045.py`（11 项）：

1. 同一节点材料、人工、专业分包费共存时分类与金额正确、直接明细与合计一致
2. 父节点直接成本与后代汇总分离，子节点不重复计入项目总额
3. 父子节点金额不重复计入项目总额
4. 项目级未分配成本不进入节点明细，项目级核对一致
5. draft / cancelled / 冲正 / 更正记录遵循原模块有效性规则，更正后只计最终金额
6. 专业分包费更换 WBS 归属后旧节点扣除、新节点增加，历史记录可追溯（原记录标记 superseded）
7. 同一来源不重复出现在明细中，重复查询结果一致
8. 查询明细不修改任何业务状态（支出、归集记录、WBS 前后快照一致）
9. 单一来源不可用时其余来源照常展示并准确说明不可用原因（单条人工明细不可解析与整体来源失败两种）
10. 三类成本与后代混合场景的金额核对
11. 不存在的节点返回 404 且消息明确

实际结果：

| 检查 | 结果 |
| --- | --- |
| 045 专项 | 11 passed |
| 专项 + 实际成本相关回归（树 / 趋势 / 月度明细 / 预警 / 043 / 044 / cost / wbs） | 238 passed |
| 后端全量（排除 B1 数据库与真实基础设施用例） | 1528 passed, 1 deselected |
| `ruff check app tests` | All checks passed |
| `ruff format --check`（本任务 3 个文件） | 3 files already formatted |
| `mypy app` | Success: no issues found in 76 source files |

### 前端（Vitest）

新增 `apps/web/tests/components/actual-cost-wbs-breakdown.test.tsx`（9 项）：三类明细与金额核对展示、按成本类型筛选、按业务日期升序 / 降序、部分来源不可用、请求失败可重试、空数据状态、重复点击刷新不重复累计、切换节点丢弃迟到响应、切换项目丢弃迟到响应。

实际结果：

| 检查 | 结果 |
| --- | --- |
| 045 前端专项 | 9 passed |
| 前端全量 | 45 files / 787 tests passed |
| `tsc --noEmit` | 通过 |
| `eslint .` | 通过 |
| `next build` | 构建成功 |

## 五、CI

| 提交 | 运行 | 结果 |
| --- | --- | --- |
| `68b673b` feat(actual-cost): add traceable wbs cost breakdown | backend-ci `52123773106`（api-test / compose-validate / worker-test） | success |
| 同上 | frontend-ci `52123773070`（web-check） | success |

## 六、已知限制

* 人工费明细的 `business_date` 取人工费分摊记录创建日期的日期部分（人工分摊记录本身没有 `spent_on` 字段），报告中已如实标注，未改动原始数据结构。
* 穿透接口复用 `wbs_tree` 结果，若 `wbs_tree` 整体读取失败则返回 503 并列出不可用来源名称；此时无法返回部分明细（不会以 0 元冒充成功）。
* 数据存储仍为 InMemory：服务重启数据丢失、多实例之间不一致等既有边界保持不变，未引入数据库、migration 或新表。
* 未修改 B1 / B2 / B3 授权状态，未修改材料、人工、专业分包费已批准的成本确认规则，未触碰施工进度、施工日志、付款、结算等无关模块。
