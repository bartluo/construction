# P1-INTEGRATION-048-FIX-01：修复实际成本台账有效状态筛选与分页参数校验

- 基线：main `5f8938456319c19aba0d892fdc6f7a02497c46f8`
- 修复提交：`f8653f9 fix(actual-cost): correct ledger status filters and pagination validation`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-048-FIX-01 delivery report`）
- 性质：048 验收修复，不扩大范围，不改变 048 成本金额计算口径，不修改 045 / 046 / 047 已验收实现。

---

## 一、修改文件

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/actual_cost.py` | 修改（+2） | `project_cost_ledger` 增加分页参数成对校验 |
| `apps/api/tests/test_actual_cost_ledger_048.py` | 修改（+77） | 新增分页参数契约与 `corrected` 筛选测试 |
| `apps/web/src/app/(app)/cost/project-cost-ledger-panel.tsx` | 修改（+2/-1） | 有效状态选项拆分为「已冲正」「已更正」 |
| `apps/web/tests/components/project-cost-ledger.test.tsx` | 修改（+61） | 新增有效状态四项筛选与已更正分包费筛选测试 |

---

## 二、修复内容

### 1. 有效状态筛选拆分

原前端有效状态选项将「已冲正或更正」映射为 `reversed`，导致 `corrected` 状态无法通过前端选择筛出。修复后选项为：

| 选项文案 | 传参 `valid_status` |
| --- | --- |
| 全部有效状态 | （不传） |
| 有效 | `valid` |
| 来源已变更 | `source_changed` |
| 已冲正 | `reversed` |
| 已更正 | `corrected` |

- `reversed` 只筛选已冲正记录，`corrected` 只筛选已更正记录。
- 后端筛选逻辑与状态定义未重写，仅新增分页参数校验。

### 2. 分页参数契约

- `page` 与 `page_size` 必须同时提供，或同时省略。
- 仅传其中一个时，Service 抛出 `BusinessRuleError`（HTTP 422，`VALIDATION_ERROR` 语义），消息为「分页参数 page 与 page_size 必须同时提供或同时省略」。
- 两者都省略：返回完整明细（`page`、`page_size` 为 `null`）。
- 两者同时提供：按现有分页逻辑执行，排序键 `(business_date, source_code, category, source_record_id)` 不变。
- 分类汇总、项目总额、金额守恒始终基于完整数据，不受分页影响。

---

## 三、测试结果

### 后端（`apps/api`）

- 048 专项：`22 passed`（原 16 项 + 新增 6 项）
- 新增覆盖：
  - `test_ledger_pagination_params_omitted_returns_full`：均省略返回完整结果
  - `test_ledger_pagination_both_params_ok`：同时提供正确分页
  - `test_ledger_pagination_partial_params_rejected[page]`：仅传 `page` 返回 4xx（422）
  - `test_ledger_pagination_partial_params_rejected[page_size]`：仅传 `page_size` 返回 4xx（422）
  - `test_ledger_pagination_keeps_summary_consistent`：分页前后分类汇总、项目总额、守恒一致
  - `test_ledger_valid_status_corrected_filters_only_corrected`：`corrected` 仅筛出已更正记录，`reversed` 不命中
- 后端全量：`1573 passed, 2 failed, 1 deselected`
  - 2 个失败为既有日期相关用例，与本次改动无关：
    - `tests/test_document.py::test_borrow_overdue_flag`：测试硬编码 `planned_return_date=2026-12-31`，当前系统日期 2027-01-01 触发「计划归还日期不能早于今天」
    - `tests/test_labor.py::test_leave_approval_and_statistics`：同源日期依赖，`assert 0 == 2`
  - 本地复跑确认这两项在本次改动前即失败。
- Ruff：`All checks passed!`；`ruff format --check` 通过
- Mypy：`Success: no issues found in 76 source files`

### 前端（`apps/web`）

- 048 专项：`16 passed`（原 11 项 + 新增 5 项）
- 新增覆盖：
  - `valid_status=valid`、`source_changed`、`reversed`、`corrected` 四项分别传递对应参数（参数化 4 项）
  - 已更正专业分包费可被独立筛出，清空筛选后恢复完整查询
- 前端全量：`47 files / 817 tests passed`（基线 812 + 新增 5）
- ESLint：通过（exit 0）
- TypeScript：`tsc --noEmit` 通过（exit 0）
- Next.js 构建：`next build` 成功（exit 0）

---

## 四、CI 运行编号与 Job 状态

修复提交 `f8653f9`：

| Run | Workflow | 结论 | Job |
| --- | --- | --- | --- |
| 53141574794 | backend-ci | failure | worker-test: success、api-test: failure、compose-validate: success |
| 53141575071 | frontend-ci | success | web-check: success |

`api-test` 失败原因：`tests/test_document.py::test_borrow_overdue_flag` 与 `tests/test_labor.py::test_leave_approval_and_statistics`，均为既有日期硬编码用例（当前日期 2027-01-01），与本次改动无关；CI 日志显示 `2 failed, 1573 passed`。本次新增的 048 分页与 `corrected` 筛选测试在 CI 中全部通过。

---

## 五、边界确认

- 未改变 048 成本金额计算口径。
- 未修改 045、046、047 已验收实现。
- 未连接业务 PostgreSQL，未执行 DDL / DML / migration / upgrade / downgrade。
- 未新增 ORM、数据库表、索引、RLS。
- 未改变 B1 / B2 / B3 授权状态。
- 未重做 048 页面或 API，仅修复上述两个问题。
