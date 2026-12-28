# P1-INTEGRATION-047 交付报告：项目级 WBS 未分配实际成本明细穿透

> 本报告只记录本次实际实施内容与实测结果，不代表验收结论。

## 一、功能范围与文件清单

新增项目级「WBS 未分配实际成本明细」只读查询能力，覆盖材料费、人工费、专业分包费三类来源，让项目负责人从项目级未分配汇总穿透查看每一笔未分配记录的真实来源、金额、业务日期与未分配原因。复用现有仓储、Service、API 与前端模式，未重做已验收的 045 / 046，未改变现有成本计算规则。

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/actual_cost.py` | 新增 047 模型（`UnallocatedCostLine`、`UnallocatedCategorySummary`、`UnallocatedCostBreakdown`）、常量（原因代码、类别标签、口径与边界）、`ActualCostService.unallocated_breakdown()` 及三类来源读取与行构造方法、`_money_quantity()` |
| `apps/api/app/api/actual_cost.py` | 新增只读路由 `GET /projects/{project_id}/actual-costs/wbs-tree/unallocated-breakdown`（支持 `category` 筛选） |
| `apps/api/tests/test_actual_cost_unallocated_breakdown_047.py` | 新增 13 项后端真实 API 专项测试 |
| `apps/web/src/lib/api-client.ts` | 新增 047 类型与 `getUnallocatedCostBreakdown()` |
| `apps/web/src/app/(app)/cost/unallocated-cost-breakdown-panel.tsx` | 新增未分配成本明细面板组件 |
| `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx` | 未分配提示区增加「查看 WBS 未分配成本明细」入口；项目切换时重置面板状态 |
| `apps/web/tests/components/actual-cost-unallocated-breakdown.test.tsx` | 新增 11 项前端专项测试 |
| `apps/web/tests/components/actual-cost-tree.test.tsx`、`actual-cost-subcontract-wbs-allocation.test.tsx` | mock 补充 `getUnallocatedCostBreakdown` |

## 二、API 实现

```
GET /api/v1/projects/{project_id}/actual-costs/wbs-tree/unallocated-breakdown?category=material|labor|subcontract
```

* 沿用现有 `result()` 统一响应 Envelope，项目归属校验沿用 `svc` 内 `self._projects.get(project_id)` 模式（不存在返回 404）。
* 只读，不修改任何上游数据。
* `category` 只筛选返回的 `lines`；`categories` 分类汇总与项目级总额始终基于完整数据，不受筛选影响。非法类别返回业务错误。
* 未实现分页，因此不存在「汇总基于当前页」的问题。

### 响应结构

| 字段 | 说明 |
| --- | --- |
| `categories[]` | 每类来源的 `available`、`reason`、`unallocated_cost`、`unallocated_count`、`project_cost`、`allocated_cost`、`conserved`、`source_changed_cost`、`source_changed_count` |
| `lines[]` | 统一明细行，保留各来源真实凭据字段（材料 `material_*`、人工费 `labor_*`、分包 `subcontract_*`） |
| `project_material_cost` / `project_labor_cost` / `project_subcontract_cost` / `project_actual_cost` | 项目综合实际成本口径 |
| `project_wbs_allocated_cost` / `project_wbs_unallocated_cost` / `project_consistent` | 已分配 + 未分配守恒核对 |
| `source_changed_labor_cost` / `source_changed_labor_count` | 来源已变更人工费单独披露 |
| `rule` / `boundary` | 口径与边界说明 |

### 统一明细行字段

`category`、`category_label`、`business_date`、`business_date_status`（`ok` / `empty` / `invalid`）、`allocation_created_at`、`source_code`、`source_name`、`amount`、`valid_status`、`valid_status_label`、`counted`、`source_record_id`、`unallocated_reason`、`unallocated_reason_label`、各来源凭据字段、`note`。

## 三、三类来源的未分配规则

### 材料成本

* 遍历材料归集记录，按现有净额规则计算：`净额 = 归集金额 − 冲正金额`。
* `wbs_task_id` 非空且属于当前项目任务 → 计入已分配，不进入未分配列表。
* `wbs_task_id` 为空 → 未分配，原因 `NO_WBS_ALLOCATION`。
* `wbs_task_id` 非空但不在当前项目任务集 → 未分配，原因 `WBS_ALLOCATION_INVALID`。
* 已冲正记录按净额展示，`valid_status=reversed`，不重复计入冲正金额。
* 不推断材料应归属哪个 WBS 节点。

### 人工费

* 遍历人工费分摊记录，按 `source_changed` 与 `wbs_task_id` 是否属于当前项目任务集判定。
* 有效（`source_changed=false`）且未分配 → 计入有效未分配金额与未分配条数。
* 有效且已分配 → 计入已分配。
* `source_changed=true` → 保留在明细中（`valid_status=source_changed`、`counted=false`、`unallocated_reason=SOURCE_CHANGED`），**不计入有效未分配金额**，在分类汇总 `source_changed_cost` / `source_changed_count` 与顶层字段单独披露。
* 业务日期使用来源支出 `spent_on`（046 语义），分摊登记时间使用 `allocation_created_at`，两者分开；来源支出不存在 / 日期缺失 / 不可解析时沿用 046 的 `business_date_status` 与 `note` 表达，不伪造日期。
* 不把工资台账金额与人工费成本支出重复计算：只按分摊记录金额统计一次。

### 专业分包费

* 仅 `subject_type == "subcontract"` 且 `status == "confirmed"` 的支出参与统计。
* 存在有效 WBS 归集记录 → 计入已分配，不进入未分配列表。
* 已确认且无有效归集 → 未分配，展示支出 ID、编号、名称、业务日期 `spent_on`、金额、收款方与归集状态。
* 原因：存在历史归集记录（被取代或已失效）→ `WBS_ALLOCATION_REMOVED`；从未建立归集关系 → `NO_WBS_ALLOCATION`。
* draft、cancelled 及其他科目不进入未分配实际成本。
* 不推断、不自动生成 WBS 归集记录。

### 未分配原因代码

| 代码 | 含义 |
| --- | --- |
| `NO_WBS_ALLOCATION` | 从未建立 WBS 归集关系 |
| `WBS_ALLOCATION_REMOVED` | 原 WBS 归集关系已撤销或失效 |
| `WBS_ALLOCATION_INVALID` | WBS 归集关系不满足当前项目或有效性约束 |
| `SOURCE_CHANGED` | 来源已变化，保留记录但不计入有效成本 |

如现有业务模型无法可靠区分某种历史状态，如实按「从未归集」或「归集失效」返回，不猜测更细的原因。

## 四、守恒核对

* 材料：`wbs_allocated` + `unallocated` = `project_cost`（材料实际成本净额）。
* 人工费：`wbs_allocated` + `unallocated` = `project_cost`（有效人工费实际成本，不含 `source_changed`）。
* 专业分包费：`wbs_allocated` + `unallocated` = `project_cost`（已确认专业分包费）。
* 项目级：`project_wbs_allocated_cost + project_wbs_unallocated_cost = project_actual_cost`，即三类合计与现有项目综合实际成本一致。
* 每类来源有 `conserved` 标记，整体有 `project_consistent`。
* 单一来源读取失败时该类 `available=false`、`conserved=false`、`project_consistent=false` 并给出原因，不返回看似核对成功的 0 元；其余来源照常展示。

## 五、前端实现

在项目实际成本页面的 WBS 成本树面板未分配提示区增加「查看 WBS 未分配成本明细」入口，点击展开 `UnallocatedCostBreakdownPanel`：

* 展示项目未分配成本总额、材料 / 人工费 / 专业分包费分类金额、项目已分配成本、项目综合实际成本、来源已变更人工费、金额核对状态。
* 分类筛选（全部类别 / 材料费 / 人工费 / 专业分包费）。
* 明细列：成本类型、业务日期、分摊登记时间、来源编号 / 名称、金额、未分配原因（标签 + 代码）、有效状态、来源记录标识与备注。
* 人工费同时展示业务日期（来源支出 `spent_on`）与分摊登记时间。
* 来源不可用、加载中、空数据、失败（可重试）状态明确。
* 项目切换时清空旧结果，并通过请求序号丢弃迟到的旧响应；重复点击刷新不重复累计结果。
* 金额格式与现有成本工作台一致（千分位、两位小数）。
* 不新增自动分配、自动修复或批量归集操作。

## 六、测试结果

### 后端（真实 `create_app()` + `TestClient`）

`apps/api/tests/test_actual_cost_unallocated_breakdown_047.py`（13 项）：

1. 未分配材料明细返回正确来源、日志编号、日志日期、材料编号 / 名称 / 规格 / 数量、净额与原因
2. 材料冲正后未分配净额正确
3. 有有效 WBS 归集的材料不进入未分配列表
4. 未分配人工费返回来源支出业务日期与分摊登记时间
5. `source_changed` 人工费保留记录但不计入有效未分配金额，单独披露
6. 已确认且未归集的专业分包费进入未分配列表
7. 已归集专业分包费不进入未分配列表
8. draft、cancelled 及非专业分包科目不进入未分配列表
9. 三类成本分类金额与项目总额守恒
10. 某一来源不可用时其他来源仍可正常返回且核对不成立
11. 查询前后上游业务数据快照一致（只读）
12. 多条记录查询不产生逐条仓储查询
13. 分类筛选不影响汇总金额，非法类别被拒绝

| 检查 | 结果 |
| --- | --- |
| 047 专项 | 13 passed |
| 047 + 045 / 046 / 043 / 044 / 树 / 趋势 / 月度明细 / 预警 / cost / wbs / 人工费归集回归 | 285 passed |
| 后端全量（排除 B1 数据库与真实基础设施用例） | 1550 passed, 1 deselected |
| `ruff check app tests` | All checks passed |
| `ruff format --check`（本任务文件） | 3 files already formatted |
| `mypy app` | Success: no issues found in 76 source files |

### 前端（Vitest）

`apps/web/tests/components/actual-cost-unallocated-breakdown.test.tsx`（11 项）：三类未分配成本展示与分类金额、分类筛选、人工费业务日期与分摊登记时间分别展示、未分配原因与代码展示、`source_changed` 状态与金额口径、部分来源不可用、请求失败与重试、空数据、加载中、项目切换清空旧数据并丢弃迟到旧请求、重复点击刷新不重复累计。

| 检查 | 结果 |
| --- | --- |
| 047 前端专项 | 11 passed |
| 前端全量 | 45 files / 801 tests passed |
| `tsc --noEmit` | 通过 |
| `eslint .` | 通过 |
| `next build` | 构建成功 |

## 七、CI

| 提交 | 运行 | 结果 |
| --- | --- | --- |
| `886e0cf` feat(actual-cost): add unallocated cost breakdown | backend-ci `52301120583`（api-test / compose-validate / worker-test） | success |
| 同上 | frontend-ci `52301120417`（web-check） | success |

## 八、数据库及授权边界

* 未连接业务 PostgreSQL，未执行 DDL、DML、migration、upgrade 或 downgrade。
* 未新增 ORM、数据库表、索引、触发器或 RLS。
* 未改变 B1 / B2 / B3 授权状态。
* 未改变材料归集、人工费分摊、专业分包费确认与 WBS 归集规则。
* 未自动猜测或补齐 WBS 归属。
* 未修改已验收的 045 / 046 业务口径（045 节点穿透、046 人工费业务日期）。
* 数据存储仍为 InMemory，重启丢失、多实例不一致等既有边界保持不变，未描述为生产持久化能力。

## 九、已知限制

* 未分配原因依赖现有数据模型可区分的信息：材料按 `wbs_task_id` 是否为空或指向不存在任务区分；人工费按 `source_changed` 与任务归属区分；专业分包费按是否存在历史归集记录区分。若历史记录已被彻底删除、无法区分，按「从未建立归集关系」返回，不猜测更细的原因。
* 未分配人工费的构造依赖现有 `task_repository.delete` 或 `source_changed` 场景；API 层本身不提供直接「移除人工费归属」的写入口。
* 未实现分页；若未来数据量增大需要分页，必须保证汇总仍基于完整数据。
* 前端面板为只读展示，不提供自动分配、自动修复或批量归集操作。
