# P1-INTEGRATION-022 交付报告：WBS 任务人工费成本树形汇总

## 一、基线与提交

| 项目 | 值 |
| --- | --- |
| 仓库 / 分支 | `https://github.com/bartluo/construction.git` / `main` |
| 实施前 HEAD（基线） | `6bff61e44cf7daf2f54463263d685943d6120bdf`（工作区干净） |
| 功能提交 SHA | `afb05b2becf0190f0a1dd7e7999f2369e62fef5a` |
| CI 修复提交 SHA | `be1d18224502ded39fbe0ef98443a0672f22eadd`（仅测试时序，见第七节） |
| 报告提交 SHA | `bfe454088f0c33c04cad2b2063e7264cd4412c09`（报告独立提交，位于功能提交之后） |
| FIX-01 功能提交 SHA | `2ca40a3306ec5805766aeac4c015db504390a164`（详见第十节） |
| FIX-01 报告提交 SHA | `d0c144f4d590baa8037143e0882f188b8bb6123a`（报告独立提交，位于修复提交之后） |
| 推送结果 | `6bff61e..afb05b2  main -> main`、`afb05b2..be1d182  main -> main` |

## 二、修改文件

修改：

- `apps/api/app/modules/labor_cost_allocation.py`：新增树形口径字段、`TOTAL_RULE`、`tree()` 与基于 parent_id 的自底向上汇总，`task_detail` 改为返回含后代口径的节点
- `apps/api/app/api/labor_cost_allocation.py`：新增 `GET /tree`
- `apps/api/tests/test_labor_cost_allocation.py`：`_task` 辅助支持 `parent_id`
- `apps/web/src/lib/api-client.ts`：`WbsLaborCostSummary` 增加树形字段，新增 `WbsLaborCostTree` 与 `getLaborCostTree`
- `apps/web/src/app/(app)/cost/wbs-labor-cost-panel.tsx`：改为树形展示（展开/收起、直接分摊明细、来源异常标记）
- `apps/web/tests/components/labor-allocation-panel.test.tsx`：移除已迁移到树形面板的旧用例与其数据构造
- `apps/web/tests/components/settlements-workspace.test.tsx`：CI 上 `tabpanel` 断言改为异步等待（见第七节）

新增：

- `apps/api/tests/test_labor_cost_tree.py`：后端树形专项 10 项
- `apps/web/tests/components/wbs-labor-cost-tree.test.tsx`：前端树形专项 7 项

未修改：021 的分摊写入逻辑（幂等身份、指纹冲突、累计上限、并发锁、来源检测）、材料成本分摊、WBS 计划数据、工资台账。

## 三、新增 API 与字段

`GET /api/v1/projects/{project_id}/labor-cost-allocations/tree`

- `project_labor_cost`：项目人工费成本（= 有效分摊记录金额合计，唯一口径）
- `valid_allocation_count`、`source_changed_count`、`source_changed_amount`
- `nodes[]`：每个 WBS 任务一个节点，包含
  - `direct_labor_cost`、`descendant_labor_cost`、`total_labor_cost`
  - `direct_allocation_count`、`descendant_allocation_count`、`total_allocation_count`
  - `parent_id`、`level`、`lines[]`（本任务直接分摊明细，含 `source_changed`）
- `total_rule`：口径说明（直接/后代/合计不可相加；项目总额不得对节点合计求和）

`GET .../tasks/{task_id}` 与 `summary.tasks[]` 的节点同样带上述树形字段；`actual_labor_cost` 保留为“直接有效成本”的兼容别名。

## 四、树形汇总算法与金额口径

- 层级：`TaskRepository.list_tasks(project_id)` 一次取全项目任务，按 `parent_id` 建立 `parent → children` 索引；父任务 ID 不属于本项目任务集合时按顶层任务处理，因此不会混入其他项目数据。
- 遍历：从顶层任务深度优先递归，携带祖先集合；命中祖先即为循环，抛出 `BusinessRuleError`（明确错误，不会死循环）。
- 汇总：递归返回子节点后，`descendant_labor_cost = Σ 子节点 total_labor_cost`，`total_labor_cost = direct + descendant`；每个节点只计算一次，无重复累计。
- 有效成本：仅 `source_changed=false` 的记录计入；来源异常记录仍保留在 `lines[]` 中并带原因，但不计入任何成本。
- 叶子任务：`descendant_labor_cost = 0.00`、`total_labor_cost = direct_labor_cost`。
- 无成本任务：全部为 `0.00`（Decimal），不返回 `null`。
- 金额一律 `Decimal` + `quantize(0.01, ROUND_HALF_UP)`，后端无浮点累计。
- 只读：树形汇总不生成、修改或删除任何分摊记录，不写 WBS 计划数据。

## 五、前端

- 面板改为树形表格：按 `level` 缩进，父任务与叶子任务列口径一致（直接成本 / 子任务成本 / 含下级合计 / 有效分摊记录数）。
- 有子任务的行提供展开/收起按钮，收起后后代行隐藏但金额仍计入父任务合计，并提示已收起数量。
- 点击任务打开“任务直接分摊明细”，只展示该任务自身的分摊记录（不含子任务），并标注有效/来源已变更。
- 顶部展示项目人工费成本（有效分摊合计）、有效分摊记录数、来源异常记录数与金额；明确说明三种口径不可相加、项目总额不能对节点合计求和。
- 保留项目切换清理、加载中、错误与重试、空状态；收到 `labor-cost-allocations-updated` 后重新拉取树形汇总。

## 六、测试实际结果（本地实测）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端树形专项 | `pytest tests/test_labor_cost_tree.py` | 10 passed |
| 后端 021+022 专项 | `pytest tests/test_labor_cost_tree.py tests/test_labor_cost_allocation.py` | 35 passed |
| 后端全量 | `pytest -o addopts="" --tb=line -q` | 1129 passed, 2 warnings |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 69 source files |
| 前端树形+分摊专项 | `vitest run tests/components/wbs-labor-cost-tree.test.tsx tests/components/labor-allocation-panel.test.tsx` | 22 passed |
| 前端全量 | `vitest run --no-file-parallelism` | 36 files / 498 tests passed |
| ESLint | `eslint .` | exit 0 |
| TypeScript | `tsc --noEmit` | exit 0 |
| Next.js build | `next build` | exit 0 |

后端专项覆盖：单层父子、四层层级、父任务直接成本与子任务成本分别正确、父任务无直接成本但有后代成本、叶子无后代、多子任务汇总、来源异常排除且明细可追溯、任务明细口径、跨项目隔离、无成本任务为零、项目总额与有效记录一致、多次查询不生成记录且结果稳定、未知项目 404。

前端专项覆盖：多层树展示三种口径与记录数、收起/展开、父任务明细不含子任务记录、来源异常标识与不计入成本、加载/错误/重试/空状态、项目切换清理、分摊成功后刷新、口径说明可见、项目合计不等于节点合计之和。

## 七、GitHub Actions 真实结果

| 提交 | 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- | --- |
| `afb05b2` | backend-ci | `51596039605` | compose-validate / worker-test / api-test | success / success / success |
| `afb05b2` | frontend-ci | `51596039566` | web-check | **failure** |
| `be1d182` | frontend-ci | `51597335575` | web-check | success |

`51596039566` 失败原因为既有结算工作台测试 `settlements-workspace.test.tsx:210` 在 CI 慢环境下用同步 `getByRole("tabpanel")` 取面板，组件懒渲染尚未挂载；该用例与本阶段改动无关（本地连续 3 次通过）。修复仅将该断言改为 `findByRole`（等待异步渲染），未改动结算业务代码或断言期望值，并已随 `be1d182` 推送通过远程 web-check。`be1d182` 只改前端测试，未触发 backend-ci；其后端结果以 `afb05b2` 的 backend-ci 为准。以上均为真实远程运行结果，第六节数据为本地实测，二者未混用。

## 八、InMemory 与数据库治理边界

- 继续使用 InMemory Repository；数据仅保存在进程内存，服务重启即丢失，不构成持久化。
- 未新增 ORM、Alembic migration、数据库表、字段或索引；未连接本地、共享或生产业务数据库执行写操作。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态；未伪造用户身份、审批、授权或签名；未回滚或删除历史实现。

## 九、已知限制

1. 树形汇总在查询时实时计算，节点数很大时为 O(任务数)，未做缓存。
2. 循环层级已由 FIX-01 的全量循环检测覆盖并返回明确错误（见第十节）；现有 WBS 写入接口本身不允许形成循环，异常层级仅能通过受控仓储数据构造。
3. 来源已变更记录不计入任何层级的有效成本，需待后续成本调整流程处理，本阶段不自动重算。
4. 前端收起状态不跨刷新保留（刷新后默认全部展开）。
5. 父任务明细只展示直接分摊记录，不含子任务记录；子任务成本需展开后查看各子任务明细。
6. 数据刷新依赖 `labor-cost-allocations-updated` 事件与手动刷新按钮；无轮询或 WebSocket 推送。

## 十、FIX-01：补齐 WBS 独立循环层级检测

### 10.1 问题

原 `_tree_nodes()` 只从 `parent_id=None` 的顶层任务递归，并在递归中通过祖先集合检测循环；遍历结束后把未访问任务直接作为“无后代节点”加入结果。若一组任务形成没有顶层入口的独立循环（如 A→B→C→A），正常递归不会进入该循环，补偿逻辑会把它们静默返回，循环未被拒绝。

### 10.2 修复

- 新增模块级 `_reject_cycles(parents)`：在生成任何树形节点之前，对归一化后的父指针关系做三色标记 DFS，沿 parent 方向逐链上溯，链路上命中当前遍历栈内的节点即判定循环，覆盖任务集合中的每个连通分量，整体 O(n)。
- `_tree_nodes()` 在构建 `by_parent` 后立即调用 `_reject_cycles(normalized)`，通过后才执行原有自底向上汇总。
- 删除“未访问任务按无后代返回”的补偿逻辑，杜绝以“忽略异常任务”掩盖循环。
- 父指针归一化规则不变：跨项目或悬空 `parent_id` 视为顶层任务，不误报。
- 循环统一抛出既有 `BusinessRuleError(REASON_TREE_CYCLE)`，HTTP 422、错误码 `BUSINESS_RULE_VIOLATED`。
- 有效成本、来源异常、Decimal 与 ROUND_HALF_UP、父子汇总、项目总额等口径未改动；`tree()` 与 `tasks/{id}` 两条查询路径均经过该检测。

### 10.3 新增测试（`apps/api/tests/test_labor_cost_tree.py`，7 项）

通过 `_CyclicTaskRepository` 测试替身包装真实 WBS 仓储，仅篡改 `parent_id` 构造异常层级（正常 WBS API 会阻止形成循环），但仍调用真实树形汇总服务与 API：

1. 自引用任务 → 422 明确循环错误（`tree` 与 `tasks/{id}` 均拒绝）。
2. 两节点互相引用 → 422。
3. 三节点独立循环链 → 422。
4. 正常根任务与独立循环链并存 → 仍返回 422；恢复后正常层级汇总仍正确。
5. 正常多层级树（含兄弟顶层任务）→ 不误报，金额正确。
6. 悬空父 ID → 按顶层任务处理，不报错。
7. 跨项目父 ID → 不混入当前项目、不报错，另一项目数据不受影响。

断言均确认返回明确业务错误（HTTP 422 + `BUSINESS_RULE_VIOLATED` + 循环提示），而非 RecursionError、超时或空结果。

### 10.4 验证结果（本地实测）

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 树形专项（含 FIX-01） | `pytest tests/test_labor_cost_tree.py` | 17 passed |
| 后端全量 | `pytest -o addopts="" --tb=line -q` | 1136 passed, 2 warnings |
| Ruff | `ruff check .` | All checks passed |
| Mypy | `mypy app` | Success: no issues found in 69 source files |

前端未变更，未重复运行前端检查；结算工作台测试时序修复未改动。

### 10.5 远程 CI

| 提交 | 工作流 | Run ID | Job | 结果 |
| --- | --- | --- | --- | --- |
| `2ca40a3` | backend-ci | `51602494194` | compose-validate / api-test / worker-test | success / success / success |

`2ca40a3` 仅修改后端文件，未触发新的 frontend-ci；上一次前端 Run `51597335575` 对应 `be1d182`，不属于本提交的验证结果。
