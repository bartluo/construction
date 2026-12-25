# P1-INTEGRATION-026 交付报告：综合实际成本月度趋势与累计分析

## 一、阶段结论

新增只读的**综合实际成本月度趋势分析**：按月统计材料实际成本净额与有效人工费实际成本、
给出累计综合实际成本、峰值月份，并对成本明显增加的月份给出中性提示（“成本增加，建议核查”）。

023、024、025 已验收的计算口径未修改：材料净额、有效人工费、来源已变更排除、WBS 未分配成本
仍计入总额、不对 WBS 节点求和等规则全部复用，趋势只做“按业务日期归月”的统计。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前 HEAD（远程 main） | `8808f59df49a3225f26b0800be7b69deae21f14d` |
| 功能提交 SHA | `1f0e460f1008b969a9b012c01564607d31bc1a2a` |
| 报告提交 SHA | `51dce7af5bb41027895c7126d023a302d64523c7` |
| backend-ci Run ID | `51727990023`（headSha `1f0e460`） |
| frontend-ci Run ID | `51727990009`（headSha `1f0e460`） |

## 三、修改文件清单

新增：

- `apps/api/tests/test_actual_cost_trend.py`：后端专项测试（27 项，含 6 项参数化非法月份）。
- `apps/web/src/app/(app)/cost/actual-cost-trend-panel.tsx`：趋势分析面板。
- `apps/web/tests/components/actual-cost-trend.test.tsx`：前端专项测试（12 项）。

修改：

- `apps/api/app/modules/actual_cost.py`：新增 `TrendMonthItem` / `TrendDateIssue` /
  `ActualCostTrend` 模型与 `ActualCostService.trend()`；`BudgetSource` 协议增加
  `get_expense`（用于追溯人工费来源支出业务日期）。
- `apps/api/app/api/actual_cost.py`：新增 `GET /trend`。
- `apps/web/src/lib/api-client.ts`：新增 `ActualCostTrend` 类型与 `getActualCostTrend`。
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载趋势面板（023 综合成本树之后）。

未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未改动治理状态。

## 四、API 请求与响应示例

```
GET /api/v1/projects/{project_id}/actual-costs/trend?start_month=2026-01&end_month=2026-03
```

```json
{
  "data": {
    "project_id": "p-xxx",
    "currency": "CNY",
    "start_month": "2026-01",
    "end_month": "2026-03",
    "month_count": 3,
    "monthly_items": [
      {
        "month": "2026-02",
        "material_cost": "600.00",
        "labor_cost": "500.00",
        "actual_cost": "1100.00",
        "cumulative_material_cost": "600.00",
        "cumulative_labor_cost": "500.00",
        "cumulative_actual_cost": "1100.00",
        "material_record_count": 1,
        "labor_record_count": 2,
        "material_reversal_amount": "400.00",
        "month_increase": true,
        "previous_active_month": null,
        "previous_month_amount": null,
        "increase_amount": null,
        "increase_percent": null,
        "increase_note": ""
      }
    ],
    "material_total": "600.00",
    "labor_total": "500.00",
    "actual_cost_total": "1100.00",
    "cumulative_total": "1100.00",
    "peak_month": "2026-02",
    "peak_month_amount": "1100.00",
    "active_month_count": 1,
    "increase_months": [],
    "growth_threshold_percent": "30",
    "material_record_count": 1,
    "labor_record_count": 2,
    "material_reversal_amount": "400.00",
    "excluded_source_changed_labor_count": 0,
    "excluded_source_changed_labor_amount": "0.00",
    "date_issues": [],
    "date_issue_count": 0,
    "date_issue_amount": "0.00",
    "outside_range_material_cost": "0.00",
    "outside_range_labor_cost": "0.00",
    "trend_rule": "…",
    "date_semantics": "…",
    "boundary": "…"
  }
}
```

参数规则：`start_month` / `end_month` 可选，必须为 `YYYY-MM`（01–12 月）；缺省分别为
`2000-01` / `2099-12`。非法格式或 `start_month` 晚于 `end_month` 返回 422（业务规则错误），
不存在项目返回 404。

## 五、日期字段及其业务语义

| 成本类型 | 使用的日期字段 | 业务语义 |
| --- | --- | --- |
| 材料成本 | `MaterialCostAllocationRecord.log_date` | 施工日志业务日期（真实发生日期） |
| 材料冲正 | 原归集记录的 `log_date` | 冲正记录本身没有独立业务日期，回到原归集月份扣减 |
| 人工费 | 来源成本支出 `Expense.spent_on`（经 `record.expense_id` 追溯） | 来源成本支出发生日期 |

- 人工费分摊记录本身只有 `created_at`（分摊登记时间），**不使用**它冒充业务发生日期；
  `date_semantics` 中明确披露这一选择。
- 不使用查询时间替代任何业务日期。
- 日期为空或无法解析（含来源支出不存在）的记录不计入任何月份，在 `date_issues` 中按
  `cost_type` / `reason` 统计条数与金额，并汇总到 `date_issue_count` / `date_issue_amount`，
  不编造月份、不静默丢弃。

## 六、月度与累计计算规则

- 全部金额使用 Decimal，两位小数 ROUND_HALF_UP，不使用浮点数累计。
- 月份按自然月升序；查询区间内无成本的月份返回 `0.00`，记录数为 0。
- 月度材料成本 = 当月 `log_date` 的归集金额合计 − 对应冲正金额合计；
  月度人工费 = 当月 `spent_on` 的 `source_changed=false` 分摊金额合计；
  月度综合实际成本 = 二者之和。
- 累计金额从查询开始月份起逐月累加，明确为**查询区间累计**，不冒充项目全生命周期累计；
  有业务日期但落在区间外的金额单独披露为 `outside_range_material_cost` /
  `outside_range_labor_cost`，不并入区间累计。
- 来源已变更人工费不进入趋势，单独披露 `excluded_source_changed_labor_count/amount`。
- 不对 WBS 节点求和后再累计；WBS 未分配的有效材料 / 人工费仍进入月度趋势。
- 不把合同金额、采购金额、工资台账金额与传统成本支出金额计入综合实际成本。

## 七、冲正日期处理规则

冲正记录只有 `created_at`，没有独立业务日期。本阶段确定并披露如下口径：**冲正金额回到其原归集
记录的 `log_date` 所在月份扣减**，即冲正不会在冲正操作当月形成新的月份成本，也不会跨月重复扣减。
实现方式是先按原归集记录 ID 聚合全部冲正金额，再按原记录月份扣减；每条归集记录只扣一次。

- 若查询区间只包含原归集月份 → 区间材料合计为净额；
- 若查询区间不包含原归集月份 → 区间材料合计为 0，该净额计入 `outside_range_material_cost`；
- 月度净额合计与 023 树、024 对比的 `material_actual_cost` 一致（测试中显式断言）。

## 八、异常识别

- 与**上一个有实际成本的月份**比较，本月综合实际成本增幅 ≥ `growth_threshold_percent`（30%）
  且增加金额 > 0 时标记 `month_increase`，同时返回本月金额、上月月份与金额、增减金额、增幅。
- 上月金额为 0 时增幅不计算（返回 `null`），只给出“上月金额为 0.00，无法计算增幅”，不产生除零。
- 首个有成本月份没有可比上月，不产生提示。
- 提示文字为中性表述（“成本增加，建议核查当月材料归集与人工费分摊记录”），不断言异常或违规；
  无机器学习、预测算法或配置系统。

## 九、测试命令与真实结果

后端（`apps/api`）：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 本阶段专项 | `pytest tests/test_actual_cost_trend.py -q` | `27 passed` |
| 相关成本回归（026/025/024/023/022/018） | `pytest tests/test_actual_cost_trend.py tests/test_actual_cost_alerts.py tests/test_budget_comparison.py tests/test_actual_cost_tree.py tests/test_labor_cost_tree.py tests/test_material_cost_allocation.py -q` | `128 passed` |
| 后端全量 | `pytest -q` | `1229 passed, 2 warnings in 255.17s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |

后端专项覆盖：多月份材料、多月份人工费、人工费按来源支出日期而非分摊登记时间归月、
材料与人工费合并、材料冲正按原归集月份扣减、区间外冲正披露、来源已变更排除、未分配材料、
未分配人工费、空月份补零与累计、累计从查询起点计算、区间边界（含跨年）、开始月份晚于结束月份、
非法月份参数（6 种）、日期缺失披露、日期语义披露、首个成本月无增长提示、增幅与中性提示、
项目隔离、不存在项目 404、GET 只读且重复查询一致（POST/DELETE 405）。

前端（`apps/web`）：

| 检查 | 结果 |
| --- | --- |
| 本阶段专项 `vitest run tests/components/actual-cost-trend.test.tsx` | `12 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `40 files / 544 tests passed` |
| ESLint `eslint .` | 退出码 0 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | `✓ Compiled successfully`，27/27 静态页 |

前端专项覆盖：月度趋势、累计趋势、材料与人工费区分、月份筛选与重置、空状态、加载状态、
错误与重试、项目切换清空、预算 / 材料归集 / 人工费分摊事件刷新（其他项目事件忽略）、
成本增加提示、日期口径说明、日期缺失与来源已变更披露。

## 十、CI 真实结果

| 工作流 | Run ID | headSha | Job | 状态 |
| --- | --- | --- | --- | --- |
| backend-ci | `51727990023` | `1f0e460` | api-test | success |
| backend-ci | `51727990023` | `1f0e460` | worker-test | success |
| backend-ci | `51727990023` | `1f0e460` | compose-validate | success |
| frontend-ci | `51727990009` | `1f0e460` | web-check | success |

以上为 GitHub Actions 实际运行结果，非本地推断。

## 十一、数据库与治理边界

- 继续使用 InMemory Repository，数据仅保存在服务进程内存，重启后丢失。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未连接本地、共享或生产业务数据库。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、测试通过与 CI 全绿均不构成数据库实施授权。
- 趋势接口只读：不新增成本登记、分摊、预算或付款业务，不修改任何上游记录。
- 023、024、025 已验收的计算口径未修改。

## 十二、已知限制

1. 冲正没有独立业务日期，按原归集记录 `log_date` 归月；若业务上希望“冲正按冲正发生月份体现”，
   需要先在上游记录中增加冲正业务日期字段，本阶段未擅自变更口径。
2. 人工费按来源成本支出 `spent_on` 归月；一次支出跨多个月的人工费（例如跨月工资）会全部计入
   支出日期所在月份，不做跨月拆分。
3. 来源已变更人工费不进入趋势，只在总量字段中披露，未提供其按月的分布。
4. `month_increase` 阈值为固定 30%，属于轻量提示，不代表异常或违规结论。
5. 前端使用现有 CSS 条形图展示相对高低，不是独立图表库渲染。
