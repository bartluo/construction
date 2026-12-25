# P1-INTEGRATION-027 交付报告：综合实际成本月度明细穿透与来源追溯

## 一、阶段结论

在 026 月度趋势基础上新增只读的**月度明细穿透**：点击某个月份即可查看该月综合实际成本的逐笔材料
与人工费记录、业务来源凭据（施工日志、材料、成本支出、工资来源）、冲正金额与净额、WBS 归属，
以及来源已变更、WBS 未分配、日期缺失等异常记录。明细汇总与 026 趋势同月金额逐项一致（接口返回
`trend_consistent` 并在测试中双重校验）。

023—026 已验收的计算口径未修改，明细仅按同一业务日期口径归月并展示来源，不重算成本。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前 HEAD（远程 main） | `595665b7d1be141db5f825858a66a19c18999705` |
| 功能提交 SHA | `954571cc47c568397b95fd6627bffaabf4495ecd` |
| 报告提交 SHA | `29939fc25d273e166c2b6d7c6a03cd59dd7436e1` |
| backend-ci Run ID | `51731098020`（headSha `954571c`） |
| frontend-ci Run ID | `51731098213`（headSha `954571c`） |

## 三、修改文件清单

新增：

- `apps/api/tests/test_actual_cost_monthly_details.py`：后端专项测试（26 项，含 4 项参数化非法月份）。
- `apps/web/tests/components/actual-cost-monthly-details.test.tsx`：前端专项测试（13 项）。

修改：

- `apps/api/app/modules/actual_cost.py`：新增 `MonthlyMaterialDetail`（继承 023 的
  `WbsMaterialCostLine`）、`MonthlyLaborDetail`、`MonthlyDetailIssue`、`ActualCostMonthlyDetails`
  模型与 `ActualCostService.monthly_details()`；`DETAIL_RULE` / `DETAIL_BOUNDARY` 口径说明。
- `apps/api/app/api/actual_cost.py`：新增 `GET /monthly-details`。
- `apps/web/src/lib/api-client.ts`：新增明细类型与 `getActualCostMonthlyDetails`。
- `apps/web/src/app/(app)/cost/actual-cost-trend-panel.tsx`：每月增加“查看明细”入口与月度明细区域。

未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未改动治理状态。

## 四、API 请求与响应示例

```
GET /api/v1/projects/{project_id}/actual-costs/monthly-details?month=2026-02
```

```json
{
  "data": {
    "project_id": "p-xxx",
    "month": "2026-02",
    "currency": "CNY",
    "material_total": "800.00",
    "labor_total": "500.00",
    "actual_cost_total": "1300.00",
    "material_record_count": 1,
    "labor_record_count": 1,
    "material_original_total": "1000.00",
    "material_reversal_total": "200.00",
    "material_reversal_count": 1,
    "unallocated_material_total": "0.00",
    "unallocated_labor_total": "0.00",
    "source_changed_labor_count": 0,
    "source_changed_labor_amount": "0.00",
    "material_details": [
      {
        "allocation_id": "mca-xxx",
        "site_log_id": "log-xxx",
        "log_no": "LOG-2026-0210",
        "log_date": "2026-02-10",
        "usage_record_id": "usage-xxx",
        "movement_id": "mv-xxx",
        "material_id": "mat-xxx",
        "material_name": "钢筋",
        "specification": "HRB400",
        "quantity": "10.000",
        "unit_price": "100.00",
        "amount": "1000.00",
        "reversed_amount": "200.00",
        "net_amount": "800.00",
        "wbs_task_id": "task-xxx",
        "wbs_task_code": "3.1",
        "wbs_task_name": "主体结构",
        "wbs_allocated": true,
        "reversal_ids": ["mcr-xxx"],
        "reversal_reasons": ["现场退回"]
      }
    ],
    "labor_details": [
      {
        "allocation_id": "lca-xxx",
        "expense_id": "exp-xxx",
        "expense_code": "EXP-001",
        "expense_name": "人工费-李四 工资",
        "spent_on": "2026-02-28",
        "subject_code": "01",
        "subject_name": "人工费",
        "amount": "500.00",
        "wage_code": "W-001",
        "wbs_task_code": "3.1",
        "wbs_task_name": "主体结构",
        "wbs_allocated": true,
        "source_changed": false,
        "counted": true
      }
    ],
    "source_changed_labor_details": [],
    "date_issues": [],
    "date_issue_count": 0,
    "date_issue_amount": "0.00",
    "trend_consistent": true,
    "trend_material_cost": "800.00",
    "trend_labor_cost": "500.00",
    "trend_actual_cost": "1300.00",
    "detail_rule": "…",
    "boundary": "…"
  }
}
```

`month` 必填，必须为 `YYYY-MM`；非法格式返回 422，不存在项目返回 404。

## 五、来源追溯字段

材料明细（`material_details`）：`allocation_id`（归集记录）、`site_log_id` / `log_no` / `log_date`
（施工日志来源）、`usage_record_id`（日志用量记录）、`movement_id`（出库流水）、`material_id` /
`material_code` / `material_name` / `specification` / `unit`（材料）、`quantity` / `unit_price` /
`amount`（原金额）、`reversed_quantity` / `reversed_amount` / `net_amount`（冲正与净额）、
`wbs_task_id` / `wbs_task_code` / `wbs_task_name` / `wbs_allocated`（WBS 归属）、`reversal_ids` /
`reversal_reasons`（冲正记录追溯）、`source`、`created_at`。

人工费明细（`labor_details` / `source_changed_labor_details`）：`allocation_id`、`expense_id` /
`expense_code` / `expense_name` / `spent_on`（成本支出来源与业务日期）、`subject_code` /
`subject_name`（成本科目）、`amount`、`wage_id` / `wage_code`（工资来源）、`labor_conversion_id`
（工资转人工费凭据）、WBS 字段、`source_changed` / `source_changed_reason` / `counted`、`created_at`。

## 六、冲正与来源异常处理规则

- 材料净额 = 原归集金额 − 该归集记录的全部冲正金额；每条归集记录只出现一次，冲正只以其
  `original_allocation_id` 关联到原记录，不单独成行、不重复扣减。
- 冲正归属原归集记录的 `log_date` 月份（与 026 一致）；查询其他月份时该月冲正金额为 0。
- 人工费按来源成本支出 `spent_on` 归月，不使用分摊记录 `created_at`。
- `source_changed=true` 的人工费记录只出现在 `source_changed_labor_details`，`counted=false`，
  不计入 `labor_total` / `actual_cost_total`。
- WBS 未分配的材料与人工费仍计入月度总额，并汇总到 `unallocated_material_total` /
  `unallocated_labor_total`。
- 日期缺失（材料 `log_date` 为空、支出 `spent_on` 为空）或来源支出不存在的记录，金额不丢弃，
  以 `date_issues`（`cost_type` / `reason` / `record_id` / `amount` / `source_id`）披露，
  并汇总 `date_issue_count` / `date_issue_amount`；不猜测来源、不编造月份。

## 七、与 026 趋势金额一致性验证

- 接口内部以同一 `trend(project_id, month, month)` 结果回填 `trend_material_cost` /
  `trend_labor_cost` / `trend_actual_cost` 并计算 `trend_consistent`。
- 测试 `test_summary_consistent_with_trend`（材料 + 冲正 + 人工费混合）逐字段比对材料、人工费、
  合计与记录数；`test_consistent_across_months` 对区间内每个月逐月比对 `actual_cost_total`。
- 前端明细区域展示“与 026 月度趋势金额一致”的校验结论。

## 八、本地测试与静态检查结果（本地执行，非 CI）

后端（`apps/api`，本地执行）：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 本阶段专项 | `pytest tests/test_actual_cost_monthly_details.py -q` | `26 passed` |
| 相关成本回归（027/026/025/024/023/022/018） | 6 个测试文件联合运行 | `154 passed` |
| 后端全量 | `pytest -q` | `1255 passed, 2 warnings in 242.83s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |

后端专项覆盖：材料逐笔字段、人工费逐笔字段、冲正明细与原因、原归集与冲正关联（多笔冲正）、
冲正后净额、冲正不进入其他月份、人工费按 `spent_on` 归月、来源已变更展示但不计入、未分配材料、
未分配人工费、WBS 任务编码与名称、施工日志来源可回溯、成本支出来源可回溯、日期缺失披露、
来源支出不存在披露、与 026 趋势一致（单月 + 逐月）、多笔记录不重复、项目隔离、非法月份（4 种）、
缺少 month 参数、不存在项目 404、GET 只读无副作用且 POST/DELETE 405、空月份返回 0。

前端（`apps/web`，本地执行）：

| 检查 | 结果 |
| --- | --- |
| 本阶段专项 `vitest run tests/components/actual-cost-monthly-details.test.tsx` | `13 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `41 files / 557 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | `✓ Compiled successfully`，27/27 静态页 |

前端专项覆盖：月份明细入口、点击加载、材料明细展示、人工费明细展示、冲正信息展示、来源已变更标识、
未分配成本与无法追溯记录展示、月份切换、关闭明细、空明细状态、加载失败与重试、项目切换清空、
成本事件同时刷新趋势与明细。

## 九、GitHub Actions 远程 CI 结果

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| backend-ci | `51731098020` | `954571c` | api-test | success |
| backend-ci | `51731098020` | `954571c` | worker-test | success |
| backend-ci | `51731098020` | `954571c` | compose-validate | success |
| frontend-ci | `51731098213` | `954571c` | web-check | success |

以上为 GitHub Actions 实际运行结果，与第八节本地结果分开记录。

## 十、数据库与治理边界

- 继续使用 InMemory Repository，数据仅保存在服务进程内存，重启后丢失。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未连接本地、共享或生产业务数据库。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、本地测试通过与 CI 全绿均不构成数据库实施授权。
- 明细接口只读：不修改任何施工日志、材料归集、冲正、成本支出或人工费分摊记录。
- 023—026 已验收的计算规则未修改。

## 十一、已知限制

1. 人工费按来源支出 `spent_on` 整体归月，一次支出跨月不做拆分（与 026 一致）。
2. 来源已变更人工费只在异常明细中按 `spent_on` 所属月份展示，其金额不进入任何月度有效成本。
3. 日期缺失记录没有月份归属，因此在任意月份查询中都会作为“未计入任何月份”的异常记录披露。
4. 材料冲正没有独立业务日期，只按原归集记录的 `log_date` 归月（与 026 一致）。
5. 前端明细沿用现有 CSS 与列表样式，未引入新 UI 依赖；明细较长时按列表纵向展开，未做虚拟滚动。
