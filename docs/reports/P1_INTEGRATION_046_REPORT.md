# P1-INTEGRATION-046 交付报告：人工费 WBS 明细业务日期语义修正

> 本报告只记录本次实际实施内容与实测结果，不代表验收结论。

## 一、任务范围

修正 P1-INTEGRATION-045 节点综合实际成本穿透中**人工费明细**的日期语义：`business_date` 不再取人工费分摊记录的 `created_at`（分摊登记日期），改为追溯来源成本支出的 `spent_on`（业务发生日期）。只改日期语义，不改动人工费金额、有效性、`source_changed`、WBS 归属及成本确认规则。

### 两个时间概念

| 字段 | 含义 | 来源 |
| --- | --- | --- |
| `business_date` | 成本业务发生日期 | 来源成本支出 `spent_on`（材料费仍用施工日志 `log_date`，专业分包费仍用支出 `spent_on`） |
| `allocation_created_at` | 分摊登记时间 | 人工费分摊记录 `created_at` 的完整 ISO 时间 |

两者分别展示、互不混淆，不删除也不互相替代。

### 新增字段与默认值策略

| 字段 | 类型 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `business_date` | string | `""` | 业务日期；不可用时留空（原本就是字符串，未改变类型） |
| `business_date_status` | `"ok" \| "empty" \| "invalid"` | `"ok"` | 业务日期可用性：正常 / 来源未提供 / 不可解析 |
| `allocation_created_at` | string \| null | `null` | 分摊登记时间；人工费明细填充，其他来源为空 |

既有字段全部保留，新增字段均有明确类型与默认值，向后兼容。

## 二、实现说明

* `apps/api/app/modules/actual_cost.py`
  * `WbsCostBreakdownLine` 新增 `business_date_status`、`allocation_created_at`。
  * 新增 `_resolve_business_date()`：解析来源日期；缺失 → `("", "empty", "来源支出日期缺失，业务日期不可用")`，不可解析 → `("", "invalid", "来源支出日期不可解析（…），业务日期不可用")`；正常 → `(YYYY-MM-DD, "ok", "")`。
  * `_labor_breakdown_line(line, expenses)`：业务日期取 `expense.spent_on`，分摊登记时间保留 `line.created_at`；来源支出不存在 / 日期缺失 / 不可解析时业务日期留空，状态标记不可用，原因写入 `note`（不覆盖既有的 `source_changed_reason`，以分号追加）。
  * 新增 `_labor_source_expenses(project_id, target)`：本次请求内一次性调用 `self._costs.list_expenses(project_id)` 建立 `expense_id → Expense` 映射，仅保留该节点人工费明细引用到的支出；不逐条查询、不引入全局缓存、不改变仓储生命周期。
  * `_breakdown_lines(project_id, target)` 按来源分别构造明细行，人工费映射构建与行构造都在同一 `try` 内，失败时由既有机制标记该来源不可用，其余来源照常展示。
* `apps/web/src/lib/api-client.ts`：`WbsCostBreakdownLine` 增加 `business_date_status`、`allocation_created_at`。
* `apps/web/src/app/(app)/cost/wbs-cost-breakdown-panel.tsx`：
  * 业务日期列：正常显示日期；不可用时显示「业务日期不可用 / 业务日期不可解析」徽标，不显示空白。
  * 新增「分摊登记时间」列。
  * 排序时业务日期不可用的行固定排在末尾。

## 三、来源缺失或日期不可用时的处理

* 不使用当前日期补值。
* 不把 `created_at` 冒充业务发生日期。
* `business_date` 留空，`business_date_status` 标记 `empty`（来源支出不存在或日期缺失）或 `invalid`（日期不可解析）。
* `note` 给出可理解原因，例如「来源支出日期缺失，业务日期不可用」「来源支出日期不可解析（…），业务日期不可用」。
* 金额、有效性口径不变：来源支出已不存在时，仍按既有规则标记 `source_changed`、`counted=false`、不计入有效成本，同时保留分摊登记时间与异常状态。

## 四、性能影响说明

* 明细查询原先不读取成本支出；本次为获取业务日期，在**单次请求内**调用一次 `list_expenses(project_id)`（InMemory 实现为遍历项目支出桶），随后按 `expense_id` 建立映射，避免对每条人工费分摊逐条查询。
* 无全局缓存、无跨请求共享、未改变仓储生命周期；材料费、专业分包费路径未增加任何读取。
* 当节点没有人工费明细时不调用 `list_expenses`。
* 现有 `wbs_tree` 自身的统计路径保持不变。

## 五、测试用例与实际结果

### 后端（真实 `create_app()` + `TestClient`）

新增 `apps/api/tests/test_actual_cost_labor_date_046.py`（9 项）：

1. 分摊登记日期与来源支出日期不同时，`business_date` 为来源支出 `spent_on`
2. `allocation_created_at` 准确展示分摊登记时间（与分摊记录 `created_at` 一致）
3. 多条人工费分摊关联同一支出时业务日期一致
4. 来源支出不存在时不伪造业务日期，状态标记 `empty` 并说明原因
5. 日期缺失 / 不可解析时明确标记不可用（`_resolve_business_date` 函数级验证 + 明细行构造验证）
6. `source_changed=true` 的人工费仍不计入有效成本，保留来源日期与异常状态
7. 材料费（日志日期）与专业分包费（支出日期）口径不受影响
8. 明细查询不改变任何业务数据（支出、分摊记录、WBS 前后快照一致）
9. 本次请求内来源支出映射只建立一次（多条分摊不重复查询）

实际结果：

| 检查 | 结果 |
| --- | --- |
| 046 专项 | 9 passed |
| 专项 + 045 / 043 / 044 / 实际成本树 / 趋势 / 月度明细 / 预警 / cost / wbs 回归 | 247 passed |
| 后端全量（排除 B1 数据库与真实基础设施用例） | 1537 passed, 1 deselected |
| `ruff check app tests` | All checks passed |
| `ruff format --check`（本任务文件） | 2 files already formatted |
| `mypy app` | Success: no issues found in 76 source files |

### 前端（Vitest）

`apps/web/tests/components/actual-cost-wbs-breakdown.test.tsx` 新增 3 项（合计 12 项）：

* 人工费业务日期展示为来源支出日期，并同时展示分摊登记时间
* 业务日期不可用时显示明确说明而非空白
* 业务日期不可用的行排序时排在末尾
* 原有分类筛选、排序、项目/节点切换隔离、部分来源不可用等用例全部保留并通过

实际结果：

| 检查 | 结果 |
| --- | --- |
| 穿透面板专项 | 12 passed |
| 前端全量 | 45 files / 790 tests passed |
| `tsc --noEmit` | 通过 |
| `eslint .` | 通过 |
| `next build` | 构建成功 |

## 六、CI

| 提交 | 运行 | 结果 |
| --- | --- | --- |
| `6987efa` fix(actual-cost): use source expense date for labor breakdown | backend-ci `52127002900`（api-test / compose-validate / worker-test） | success |
| 同上 | frontend-ci `52127002727`（web-check） | success |

## 七、未改变的边界

* 未连接业务 PostgreSQL，未执行 DDL、DML、migration、upgrade 或 downgrade。
* 未新增 ORM、表、索引、触发器或 RLS。
* 未改变 B1 / B2 / B3 授权状态。
* 未修改 045 已验收的成本核算口径（金额、有效性、直接 / 后代汇总、未分配、守恒核对）。
* 未修改工资发放、付款、结算及成本确认业务。
* 数据存储仍为 InMemory，重启丢失、多实例不一致等既有边界保持不变。
* 已知限制：`spent_on` 在数据模型中是 `date` 类型，因此「不可解析」分支在当前 API 数据路径下不会自然出现，已通过 `_resolve_business_date` 函数级用例与明细行构造用例覆盖；来源支出不存在 / 日期缺失场景由 API 用例覆盖。
