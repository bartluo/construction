# P1-INTEGRATION-048：项目实际成本综合明细台账 交付报告

- 基线：main `a1949e19c081ff608ccad09ea3091fd8e9144fd3`
- 功能提交：`33e3e4d feat(actual-cost): add unified project cost ledger`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-048 delivery report`）
- 范围：仅综合查询与展示，不改变材料费 / 人工费 / 专业分包费的成本计算与归集规则。

---

## 一、功能与文件清单

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/actual_cost.py` | 修改 | 新增 048 台账模型与 `ActualCostService.project_cost_ledger` 及三类来源读取方法 |
| `apps/api/app/api/actual_cost.py` | 修改 | 新增只读路由 `GET /projects/{project_id}/actual-costs/cost-ledger` |
| `apps/api/tests/test_actual_cost_ledger_048.py` | 新增 | 16 项真实 API 专项测试（`create_app()` + `TestClient`） |
| `apps/web/src/lib/api-client.ts` | 修改 | 新增台账类型与 `getProjectCostLedger` |
| `apps/web/src/app/(app)/cost/project-cost-ledger-panel.tsx` | 新增 | 台账面板：汇总、分类汇总、异常金额、筛选、明细表格、凭据、状态 |
| `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx` | 修改 | 增加「查看实际成本综合明细台账」入口与面板挂载、项目切换清空 |
| `apps/web/tests/components/project-cost-ledger.test.tsx` | 新增 | 11 项前端专项测试 |

复用关系：材料净额、人工费业务日期追溯、专业分包费已确认口径均复用既有 `_material_net` / `_resolve_business_date` / `_subcontract_expenses` / `_subcontract_wbs_index` / `_labor_*` 规则，未重复实现计算逻辑，未修改 045 / 046 / 047 的已验收方法。

---

## 二、API 与字段结构

### 路由

```
GET /api/v1/projects/{project_id}/actual-costs/cost-ledger
```

只读查询。查询参数（全部可选）：

| 参数 | 说明 |
| --- | --- |
| `category` | `material` / `labor` / `subcontract` |
| `date_from` / `date_to` | 业务日期起止（含）`YYYY-MM-DD`，仅匹配 `business_date_status == "ok"` |
| `wbs_task_id` | WBS 任务 ID |
| `allocation_status` | `allocated` / `unallocated` |
| `valid_status` | `valid` / `source_changed` / `reversed` / `corrected` |
| `keyword` | 匹配来源编号、来源名称、业务凭据、记录 ID、备注 |
| `page` / `page_size` | 可选分页（`page >= 1`，`1 <= page_size <= 500`） |

非法 `category` / `allocation_status` / `valid_status` 返回 4xx 业务规则错误。

### 统一明细行 `ProjectCostLedgerLine`

统一字段：`category`、`category_label`、`business_date`、`business_date_status`、`allocation_created_at`、`source_code`、`source_name`、`amount`、`wbs_task_id`、`wbs_task_code`、`wbs_task_name`、`allocation_status`、`allocation_status_label`、`valid_status`、`valid_status_label`、`counted`、`source_record_id`、`source_reference`、`note`。

保留三类来源真实凭据字段：
- 材料：`material_allocation_id`、`material_log_no`、`material_log_date`、`material_code`、`material_name`、`material_specification`、`material_quantity`、`material_reversed_amount`
- 人工费：`labor_allocation_id`、`labor_expense_id`、`labor_expense_code`、`labor_expense_name`、`labor_wage_id`、`labor_conversion_id`、`labor_source_changed`
- 专业分包费：`subcontract_expense_id`、`subcontract_expense_code`、`subcontract_expense_name`、`subcontract_payee`、`subcontract_allocation_record_id`、`subcontract_allocation_operation`

`source_record_id` 保留各自原始记录 ID（材料归集 ID / 人工费分摊 ID / 分包支出 ID），不拼接、不虚构。

### 分类汇总 `LedgerCategorySummary`

`category`、`category_label`、`available`、`reason`、`project_cost`、`allocated_cost`、`unallocated_cost`、`allocated_count`、`unallocated_count`、`source_changed_cost`、`source_changed_count`、`line_count`、`conserved`。

### 台账响应 `ProjectCostLedger`

`project_id`、`categories[]`、`lines[]`、`total_lines`、`page`、`page_size`、`project_material_cost`、`project_labor_cost`、`project_subcontract_cost`、`project_actual_cost`、`allocated_cost`、`unallocated_cost`、`source_changed_labor_cost`、`source_changed_labor_count`、`reconciled`、`reconcile_message`、`rule`、`boundary`。

---

## 三、三类成本来源口径

### 材料费
- 复用净额规则：归集金额 − 对应冲正金额（按 `original_allocation_id` 聚合冲正记录）。
- 业务日期取施工日志 `log_date`。
- 有效 WBS 任务存在 → `allocation_status="allocated"` 并展示任务编号/名称；无 WBS 或任务归属无效 → `unallocated`。
- 冲正记录不单独成行、不重复计入；有冲正的行标记 `valid_status="reversed"`，`amount` 为净额。

### 人工费
- 只使用人工费分摊记录金额。
- 业务日期追溯来源支出 `spent_on`，`business_date_status` 为 `ok` / `empty` / `invalid`；日期不可用时不伪造。
- `allocation_created_at` 保留分摊记录 `created_at`。
- `source_changed=true` 保留记录，`counted=false`，`valid_status="source_changed"`，单独披露，不计入有效成本。
- 有效记录按 WBS 归属标记已分配 / 未分配。

### 专业分包费
- 仅 `subject_type == "subcontract"` 且 `status == "confirmed"`。
- 金额取最终有效支出 `Expense.amount`（更正后金额）。
- 业务日期取 `spent_on`。
- 有效 WBS 归集存在 → 已分配，否则未分配。
- draft、cancelled、其他成本科目不纳入台账。

---

## 四、筛选与分页规则

- 筛选只作用于 `lines`，不改变 `categories` 汇总、项目总额与 `reconciled`。
- 排序：`(business_date, source_code, category, source_record_id)`，`source_record_id` 为最终排序键，保证稳定。
- 分页：`total_lines` 为完整筛选结果数量；`lines` 为切片；汇总字段始终基于完整数据。
- 日期筛选仅匹配 `business_date_status == "ok"` 的行，异常日期行不参与日期范围匹配。

---

## 五、金额守恒核对结果

- `已分配有效成本 + 未分配有效成本 = 项目综合实际成本`，`reconciled=true` 时成立。
- 三类分类金额之和 = 项目综合实际成本。
- 来源不可用：该类 `available=false`、`reason` 给出原因，`reconciled=false`、`reconcile_message` 提示；其他来源仍独立展示。
- 测试 `test_ledger_reconciliation`：材料 2000.00 + 人工 100.00 + 分包 1000.00 = 3100.00；已分配 1700.00 + 未分配 1400.00 = 3100.00，核对一致。
- 测试 `test_ledger_source_unavailable`：材料来源抛错时 `reconciled=false`，人工费 / 分包费仍正常展示。

---

## 六、后端测试结果

- 048 专项：`16 passed`（`tests/test_actual_cost_ledger_048.py`）
- 相关回归（043/044/045/046/047/树）：`118 passed`
- 后端全量：`1566 passed, 1 deselected`（基线 1550 + 新增 16）
- Ruff：`All checks passed!`；`ruff format --check` 3 files already formatted
- Mypy：`Success: no issues found in 76 source files`

048 专项覆盖：三类成本统一进入台账、已分配与未分配区分、材料冲正净额、人工费业务日期与登记时间分别保留、`source_changed` 不计入有效成本、专业分包只统计已确认科目、draft/cancelled/其他科目排除、WBS 任务归属、日期筛选、类别/WBS 筛选不改变项目汇总、来源不可用时核对不成立、查询前后上游快照一致、多记录无 N+1 仓储访问、分页无重复无遗漏且汇总不受影响、金额守恒、非法筛选拒绝。

---

## 七、前端测试结果

- 048 专项：`11 passed`（`tests/components/project-cost-ledger.test.tsx`）
- 前端全量：`47 files / 812 tests passed`（基线 45 files / 801 tests + 新增 1 file / 11 tests）
- ESLint：通过（exit 0）
- TypeScript：`tsc --noEmit` 通过
- Next.js 构建：`next build` 成功

前端专项覆盖：三类成本统一展示、已分配与未分配状态、类别筛选、日期筛选、WBS 筛选、分配状态筛选、有效状态筛选、关键字筛选、来源凭据展示、`source_changed` 异常展示、筛选变化不重复累计金额、项目切换清空旧数据、迟到旧请求隔离、加载/失败/重试/空数据、金额汇总与后端响应一致、来源不可用展示。

---

## 八、CI 运行编号与 Job 结果

功能提交 `33e3e4d`：

| Run | Workflow | 状态 | Job |
| --- | --- | --- | --- |
| 52311889394 | backend-ci | success | worker-test: success、api-test: success、compose-validate: success |
| 52311889587 | frontend-ci | success | web-check: success |

---

## 九、数据库与授权边界

- 未连接业务 PostgreSQL，未执行任何 DDL / DML / migration / upgrade / downgrade。
- 未新增 ORM 模型、数据库表、索引、触发器或 RLS。
- 未改变 B1 / B2 / B3 授权状态。
- 未改变材料费、人工费、专业分包费原有业务规则；未自动补齐 WBS 归属、未自动确认成本、未修改来源业务数据。
- 未修改 045 / 046 / 047 已验收口径。
- 数据仍由现有 InMemory Repository 保存，仅用于开发与测试，不代表生产持久化能力。

---

## 十、已知限制

- 台账为只读综合查询，不提供归集、冲正、确认或修改操作。
- 分页仅对明细 `lines` 生效；汇总字段始终为完整数据。
- 日期筛选仅匹配业务日期状态为 `ok` 的记录；日期不可用的行不会因日期范围被命中。
- 来源不可用时，该类汇总金额以 `0.00` 占位并标记 `available=false`，`reconciled=false`，需结合 `reason` 判断，不得视为已成功读取。
- WBS 任务筛选项来自当前已加载明细中的任务，切换项目后重新收集。
- InMemory 仅用于测试与开发，不具备生产持久化语义。
