# P1-INTEGRATION-023 交付报告：WBS 项目实际成本综合树

## 一、阶段结论

新增只读的 WBS 项目实际成本综合树，把**材料实际消耗成本净额**（P1-INTEGRATION-018 归集 + 019 冲正）
与**有效人工费实际成本**（P1-INTEGRATION-021 分摊，排除 `source_changed`）按同一项目的 WBS 任务层级
统一呈现。项目负责人可在成本工作台的一个统一视图中同时查看项目实际成本总额、材料实际成本、人工费
实际成本，以及每个任务的直接 / 后代 / 合计成本，并下钻查看保留原始业务凭据的直接明细。

本阶段未重新建立材料成本或人工费成本体系，未修改 018—022 的任何业务规则，未突破数据库治理边界。

## 二、基线与提交

| 项目 | SHA / 编号 |
| --- | --- |
| 实施前基线 SHA（main） | `a39fae6823f87d7a6c6adf1f0c2a7a39ab6f4d26` |
| 功能提交 SHA | `9480faf13f2a17502d610ff49fa62b1b8c218653` |
| 报告提交 SHA | `8c5d545e09d3cd2c03bc9f368d46c0e1066143bb` |
| backend-ci Run ID | `51608162714`（headSha `9480faf`） |
| frontend-ci Run ID | `51608162375`（headSha `9480faf`） |

## 三、修改文件

新增：

- `apps/api/app/modules/wbs_tree.py`：WBS 层级归一化 + 全量循环检测共享模块（从 022 抽取）。
- `apps/api/app/modules/actual_cost.py`：实际成本综合查询服务与响应模型。
- `apps/api/app/api/actual_cost.py`：只读 API 路由。
- `apps/api/tests/test_actual_cost_tree.py`：后端专项测试（24 项用例）。
- `apps/web/src/app/(app)/cost/actual-cost-tree-panel.tsx`：综合成本树面板。
- `apps/web/tests/components/actual-cost-tree.test.tsx`：前端专项测试（10 项）。

修改：

- `apps/api/app/modules/labor_cost_allocation.py`：删除本地 `_reject_cycles`，改为复用
  `wbs_tree.wbs_hierarchy`；`REASON_TREE_CYCLE` 改为引用共享常量（文案统一为
  “WBS 任务层级存在循环引用，无法计算 WBS 成本树形汇总”）。汇总口径不变。
- `apps/api/app/main.py`：装配 `app.state.actual_cost_service`，注册 `actual_cost_router`。
- `apps/web/src/lib/api-client.ts`：新增 `ActualCostTree` / `ActualCostNode` 等类型与 `getActualCostTree`。
- `apps/web/src/app/(app)/cost/cost-workspace.tsx`：挂载 `ActualCostTreePanel`（现有材料面板、人工费
  分摊面板、022 人工费树面板均保留）。

未新增 ORM、Alembic migration、数据库表 / 字段 / 索引。

## 四、API

`GET /api/v1/projects/{project_id}/actual-costs/wbs-tree`（只读，无写入入口）

响应字段（节选）：

- 项目口径：`project_material_cost`、`project_labor_cost`、`project_actual_cost`、
  `wbs_allocated_material_cost`、`wbs_unallocated_material_cost`、`wbs_unallocated_material_count`、
  `wbs_allocated_labor_cost`、`wbs_unallocated_labor_cost`、`wbs_unallocated_labor_count`、
  `material_allocation_count`、`material_reversal_count`、`material_reversed_amount`、
  `valid_labor_allocation_count`、`source_changed_labor_count`、`source_changed_labor_amount`。
- 节点字段：`wbs_task_id`、`wbs_task_code`、`wbs_task_name`、`parent_id`、`level`；
  `direct_material_cost` / `descendant_material_cost` / `total_material_cost`（及对应 `*_material_count`）；
  `direct_labor_cost` / `descendant_labor_cost` / `total_labor_cost`（及对应 `*_labor_count`）；
  `direct_actual_cost` / `descendant_actual_cost` / `total_actual_cost`；
  `source_changed_labor_count`、`source_changed_labor_amount`；
  `material_lines`、`labor_lines`（仅直接归属本任务，不含后代）。
- 口径说明：`total_rule`、`material_rule`、`labor_rule`、`unallocated_rule`、`boundary`。

材料与人工费记录数分别以 `material_*` 与 `labor_*` 前缀区分，不混用两类凭据计数。

## 五、综合成本口径

- 金额全程 `Decimal`，两位小数 `ROUND_HALF_UP`（`_money()`），不使用浮点数累计。
- 材料实际成本净额 = `Σ 归集记录金额 − Σ 冲正记录金额`，与 `GET /material-costs` 的
  `allocated_amount` 口径一致；冲正金额按原归集记录的 WBS 任务扣减。
- 人工费实际成本 = `source_changed=false` 的分摊记录金额合计；`source_changed=true` 的记录
  保留在节点 `labor_lines` 中（状态 `source_changed`，`counted=false`），不计入任何成本。
- 来源不可核实的材料数量没有归集记录（后端拒绝归集），因此不产生金额，也不按 0 元虚构入账。
- 材料预算、合同金额、采购金额、成本支出金额均不计入实际成本。

## 六、WBS 汇总规则

- 复用 022 已验证的层级规则，抽到 `app/modules/wbs_tree.py` 单一实现（三色 DFS 全量循环检测），
  022 与 023 共用，不再维护两套算法。
- 父指针归一化：父任务 ID 不属于本项目任务集合（跨项目或悬空）时按顶层任务处理，不跨项目混合。
- 检测到循环（自引用、两节点互引、三节点及以上独立循环、正常根与独立循环并存）统一抛出
  `BusinessRuleError`（HTTP 422，`BUSINESS_RULE_VIOLATED`），不静默漏算。
- 节点：`后代成本 = Σ 子节点 total_*`；`total_* = direct_* + descendant_*`；叶子任务后代为 0；
  无成本任务返回 0.00 零值节点。
- 项目总额直接由记录净额得出，**不**对节点 `total_actual_cost` 求和。

## 七、未分配 WBS 成本处理

- 材料归集记录没有 WBS 任务 ID（或不属于本项目任务集合）时：不猜测所属任务、不自动分配到根任务、
  不丢弃项目级成本，单列 `wbs_unallocated_material_cost` 与 `wbs_unallocated_material_count`，
  不计入任何节点，保留在 `project_material_cost` 中。
- 校验关系：`project_material_cost = wbs_allocated_material_cost + wbs_unallocated_material_cost`。
- 人工费分摊记录必然关联已校验的 WBS 任务；对不属于本项目任务集合的历史数据同样按未分配单列。

## 八、测试命令与真实结果

后端（`apps/api`，`.\.venv\Scripts\python.exe -m ...`）：

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 023 专项 + 022 回归 | `pytest tests/test_actual_cost_tree.py tests/test_labor_cost_tree.py -o addopts="" -q` | `41 passed`（023 24 项 + 022 17 项） |
| 后端全量 | `pytest -o addopts="" -q` | `1160 passed, 2 warnings in 257.88s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |

前端（`apps/web`，`node node_modules/...`）：

| 检查 | 结果 |
| --- | --- |
| 综合树专项 `vitest run tests/components/actual-cost-tree.test.tsx` | `10 passed` |
| 前端全量 `vitest run --no-file-parallelism` | `37 files / 508 tests passed` |
| ESLint `eslint .` | 退出码 0，无输出 |
| TypeScript `tsc --noEmit` | 退出码 0 |
| Next.js `next build`（先清理 `.next`） | 构建成功，全部路由静态预渲染 |

后端专项测试覆盖：只有材料 / 只有人工费 / 同任务双口径 / 多层材料向上汇总 / 多层人工费向上汇总 /
多层综合汇总 / 父任务无直接成本有后代成本 / 叶子后代为 0 / 无成本任务零值 / 冲正后净额 /
无 WBS 任务材料保留在项目总额 / 未分配材料不进入节点 / 来源不可核实不虚构 / `source_changed` 不计入 /
项目总额与净额一致 / 项目总额不因树形重复汇总 / 跨项目隔离 / 循环层级报错（自引用、两节点、三节点、
根与独立循环并存）/ 悬空父 ID 按顶层 / 跨项目父 ID 不混入 / 多次查询稳定且无写入（POST、DELETE 均 405）。

前端专项测试覆盖：多层综合树展示（材料、人工费分列与含下级合计）、项目总额来自后端而非节点求和、
未分配 WBS 材料提示、多层收起与展开、节点直接材料与直接人工费明细（保留日志号、采购订单、价格来源凭据）、
父任务无直接成本时明细为空、来源已变更标识、加载 / 错误 / 重试 / 空状态、项目切换清理、手动刷新与
成本变动事件刷新。

## 九、CI 真实结果

| 工作流 | Run ID | Job | 状态 |
| --- | --- | --- | --- |
| backend-ci | `51608162714` | api-test | success |
| backend-ci | `51608162714` | worker-test | success |
| backend-ci | `51608162714` | compose-validate | success |
| frontend-ci | `51608162375` | web-check | success |

以上 Run 的 `headSha` 均为功能提交 `9480faf13f2a17502d610ff49fa62b1b8c218653`。

## 十、InMemory 与数据库治理边界

- 继续使用 InMemory Repository，数据仅保存在进程内存，重启后丢失。
- 未新增 ORM、Alembic migration、数据库表 / 字段 / 索引；未连接本地、共享或生产业务数据库。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；代码完成、测试通过或 CI 通过均不构成数据库实施授权。
- 查询只读：不创建、修改或删除材料归集记录、冲正记录、人工费分摊记录、成本支出或 WBS 计划数据；
  不自动分配未分配 WBS 的材料成本；不生成付款、发票、结算申请或真实支付记录。

## 十一、已知限制

1. 材料成本净额只来自已归集的记录，不重新核实来源；来源不可核实的数量不会出现在综合树金额中
   （后端不生成归集记录），需在材料成本工作台查看待归集与来源异常明细。
2. 冲正记录按其原归集记录归属的任务扣减，不提供按冲正时间跨任务重分配的视图。
3. 人工费未分配单列仅用于防御性兼容历史数据；当前 021 分摊写入路径不会产生此类记录。
4. 循环检测依赖测试替身构造异常层级（正常 WBS API 会阻止循环关系写入）。
5. 前端金额展示使用后端返回字符串格式化，不在前端重新计算成本。

## 十二、FIX-01：来源已变更明细丢失与未分配人工费少算

### 12.1 缺陷

验收在 `apps/api/app/modules/actual_cost.py` 确认两个缺陷：

1. **来源已变更的人工费明细被丢弃。** `_labor_valid()` 对 `record.source_changed` 直接
   `continue`，记录未进入 `by_task`，前端无法从真实 API 取得这些记录；节点级
   `source_changed_labor_count` / `source_changed_labor_amount` 始终为 0；`_labor_line()` 还把
   `status` 固定为 `valid`、`counted` 固定为 `True`。
2. **未分配 WBS 的有效人工费导致项目总额少算。** 返回字典中
   `"allocated": wbs_allocated`，遗漏了有效但无法关联本项目 WBS 任务的历史记录，使
   `project_labor_cost` 与 `wbs_unallocated_labor_cost` 口径不一致。

### 12.2 修复内容

- `_labor_valid()`：
  - 关联本项目有效 WBS 任务的记录（无论是否 `source_changed`）都进入该节点的 `labor_lines`；
  - `source_changed=true` 的记录标记 `status="source_changed"`、`counted=false`，透传
    `source_changed_reason`，不计入 `direct_labor_cost`、`descendant_labor_cost`、
    `total_*` 与项目实际成本；
  - 有效记录全部计入 `project_labor_cost`：有本项目任务的进入节点，无任务或任务不属于本项目
    任务集合的进入 `wbs_unallocated_labor_cost` / `wbs_unallocated_labor_count`，不分配到根任务、
    不丢弃、不进入任何节点；
  - 返回 `"allocated": wbs_allocated + unallocated`，满足
    `project_labor_cost = wbs_allocated_labor_cost + wbs_unallocated_labor_cost`。
- `_labor_line()`：状态与计数按记录真实 `source_changed` / `source_changed_reason` 映射，
  不臆造字段。
- `_node()`：按节点直接人工费明细填写 `source_changed_labor_count` /
  `source_changed_labor_amount`（仅统计本任务直接记录，不计入后代）。
- 前端 `actual-cost-tree-panel.tsx`：新增「WBS 未分配人工费提示」，展示未分配有效人工费金额与
  记录数、`项目人工费总额 = WBS 已分配 + WBS 未分配` 核对关系，以及来源已变更金额与数量不计入
  有效成本。
- 未改动材料归集 / 冲正口径、021 分摊规则、022 树形汇总规则与 `wbs_tree.py` 循环检测规则。

### 12.3 新增测试

后端 `apps/api/tests/test_actual_cost_tree.py`：

- `test_source_changed_labor_excluded`（补充）：来源已变更记录仍出现在节点 `labor_lines`，
  `status="source_changed"`、`counted=false`、原因非空；节点直接 / 合计人工费与综合成本为 0；
  节点级与项目级来源变更数量金额准确；有效记录不受影响。
- `test_labor_unassigned_task_not_in_any_node`（新增）：有效分摊记录关联不属于本项目的任务 ID 时，
  不进入任何节点、不分配到根任务、不丢弃，进入 `wbs_unallocated_labor_cost` 与数量统计，
  并计入 `project_labor_cost` / `project_actual_cost`。
- `test_mixed_assigned_unassigned_changed_labor`（新增）：已分配 120.00 + 未分配 300.00 同时存在时
  各项金额核对；支出更正后全部来源已变更，项目人工费、已分配、未分配均为 0，来源已变更数量金额
  正确，节点来源变更统计与有效成本为 0 分别核对。

前端 `apps/web/tests/components/actual-cost-tree.test.tsx`：

- 「来源已变更的人工费明细明确标识」（补充）：真实返回的来源已变更记录显示在对应任务明细中，
  标识正确，行金额全为 0，项目总额不受影响。
- 「项目级未分配人工费提示正确且包含在项目人工费总额中」（新增）：未分配人工费金额与记录数、
  项目人工费核对关系、来源已变更提示、人工费卡片金额。

### 12.4 执行结果（真实）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 023 专项 + 022 回归 | `pytest tests/test_actual_cost_tree.py tests/test_labor_cost_tree.py` | `43 passed`（023 26 项 + 022 17 项） |
| 后端全量 | `pytest -q` | `1162 passed, 2 warnings in 235.70s` |
| Ruff | `ruff check .` | `All checks passed!` |
| Mypy | `mypy app` | `Success: no issues found in 72 source files` |
| 前端专项 | `vitest run tests/components/actual-cost-tree.test.tsx` | `11 passed` |
| 前端全量 | `vitest run --no-file-parallelism` | `37 files / 509 tests passed` |
| ESLint | `eslint .` | 退出码 0 |
| TypeScript | `tsc --noEmit` | 退出码 0 |
| Next.js build | `next build`（先清理 `.next`） | 构建成功 |

### 12.5 提交与 CI

| 项目 | SHA / 编号 |
| --- | --- |
| FIX-01 基线 SHA | `a2d08a6d0f9c055e56dc58cfc7063ac3d3bd0cb3` |
| FIX-01 功能提交 SHA | `e4198e35ab8e3122b0c72852a151e54f57586937` |
| FIX-01 报告提交 SHA | 本报告独立提交，见 `docs(P1-INTEGRATION-023): FIX-01` 提交 |
| backend-ci Run ID | `51613820103`（headSha `e4198e3`）：api-test success、worker-test success、compose-validate success |
| frontend-ci Run ID | `51613820188`（headSha `e4198e3`）：web-check success |

### 12.6 修复后已知限制

- 未分配人工费单列仍为防御性兼容：当前 021 分摊写入路径只会关联本项目已校验任务，正常数据不会
  产生未分配有效记录；测试通过测试替身覆盖该分支。
- 来源已变更记录只在节点直接明细中展示，不参与后代 / 合计汇总，符合「不计入有效成本」口径。
