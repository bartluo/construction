# P1-INTEGRATION-049-FIX-01：修复分页后 WBS 筛选选项不完整

- 基线：main `7aece1ab7922265b9b220575f16638e4bd5c9249`
- 功能提交：`987abd7 fix(actual-cost): preserve complete WBS filter options with pagination`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-049-FIX-01 delivery report`）
- 性质：前端修复，修复 P1-INTEGRATION-049 分页改造引入的 WBS 筛选选项不完整回归。

---

## 一、问题根因

P1-INTEGRATION-049 将台账改为服务端分页后，`ProjectCostLedgerPanel` 通过分页响应 `result.data.lines` 累积构建 WBS 任务筛选选项：

- 每次请求只返回当前页明细，只有出现在已访问页面中的 `wbs_task_id` 才会被加入下拉选项。
- 用户未逐页浏览时，其余页面的 WBS 任务不会出现在筛选下拉框中。
- 筛选条件变化或翻页时，选项集合随当前页明细变化，无法保证完整与稳定。

这是分页改造引入的功能退化。

---

## 二、采用的 WBS 任务数据来源

- 复用已有项目级只读 API：`GET /projects/{project_id}/wbs`（API Client 函数 `listWbsTasks(projectId)`），返回项目完整 WBS 任务列表。
- 该 API 为既有只读接口，未新增后端接口、未新增数据库表/ORM/Migration、未改变权限边界。
- 台账面板不再从分页明细累积任务选项，而是独立调用 `listWbsTasks` 加载完整任务列表（仅取 `id`、`code`、`name`）。
- 未通过反复请求所有台账分页拼接选项。
- 未修改实际成本计算、WBS 归属或成本统计口径。

---

## 三、项目切换与请求竞态处理

- 项目切换时：清空旧项目任务选项（`tasksState` 重置为 `idle`）、清空旧明细、重置筛选与分页，并使任务请求序号递增。
- 独立请求序号 `tasksSeq`：旧项目任务请求迟到时被丢弃，不覆盖新项目任务选项。
- 任务加载完成且任务列表就绪后，若已选 `wbsTaskId` 不属于新项目任务，自动清除该选择。
- 翻页与筛选变化不触发任务列表重载（任务 effect 依赖仅为 `projectId` 与 `tasksReloadToken`），任务选项在翻页后保持完整。
- 任务加载失败时展示明确的失败状态与「重试加载 WBS 任务选项」入口，不静默展示不完整选项。
- 台账明细请求仍使用既有请求序号机制隔离迟到响应。

---

## 四、修改文件

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/cost/project-cost-ledger-panel.tsx` | 修改 | 新增 `listWbsTasks` 独立加载完整 WBS 任务选项、`TasksState`、任务请求序号、项目切换清空与旧选择清除、失败与重试 UI；移除从分页明细累积任务的逻辑 |
| `apps/web/tests/components/project-cost-ledger.test.tsx` | 修改 | 新增 10 项 WBS 任务选项测试，补充 `listWbsTasks` mock 与 `wbsTask` 辅助 |

未修改后端业务代码、未修改数据库、未改变授权边界。

---

## 五、新增测试及完整测试结果

### 台账专项（`tests/components/project-cost-ledger.test.tsx`）

`38 passed`（原 28 项 + 新增 10 项）：

1. 初次加载获得完整 WBS 任务选项（独立于分页明细，断言 `listWbsTasks` 被调用）。
2. 当前台账第一页未出现的 WBS 任务仍可供筛选。
3. 翻页不改变完整任务选项，且任务列表只请求一次。
4. 筛选条件变化不缩减完整任务选项。
5. 项目切换清除旧项目任务选项并加载新项目选项。
6. 新项目任务加载完成后展示新项目选项。
7. 旧项目迟到响应不能覆盖新项目任务选项。
8. 已选择任务在翻页后保持。
9. 新项目不存在的旧任务选择被清除。
10. WBS 任务选项加载失败展示失败状态并可重试。
11. 不重复请求任务列表（避免无意义请求）。
12. WBS 筛选仍正确传递 `wbs_task_id`，与分页参数 `page`/`page_size` 同时生效。

### 回归与全量

- 前端全量 Vitest：`47 files / 841 tests passed`（基线 831 + 新增 10）
- ESLint：通过（exit 0，0 error / 0 warning）
- TypeScript：`tsc --noEmit` 通过（exit 0）
- Next.js 生产构建：`next build` 成功（exit 0）
- API Client 测试：`tests/api-client.test.ts` 6 passed（未修改）
- 后端业务代码未变更，未重复执行无关后端测试。

---

## 六、CI 运行编号与 Job 结论

功能提交 `987abd7`：

| Run | Workflow | 结论 | Job |
| --- | --- | --- | --- |
| 53151506185 | frontend-ci | success（重跑） | web-check: success |

说明：该 Run 首次执行时 `tests/components/changes-workspace.test.tsx > 变更签证工作台 > 渲染 12 个分区并默认展示变更总览` 在第 318 行 `getByRole("tabpanel")` 处失败（`1 failed, 840 passed`），与本次改动无关（本次未修改该文件及其依赖）。本地全量 841 passed、单独运行该文件 17 passed，确认为并发 flaky；使用 `gh run rerun 53151506185` 重跑后通过，web-check: success。

- 本次仅修改 `apps/web/**`，未触发 backend-ci；最近一次 backend-ci `53144409998`（`6f1ff74`）为 success，后端代码未变更。

---

## 七、后端、数据库与授权边界

- 未修改任何后端业务代码。
- 未修改 045—048 已验收业务口径；未修改 049 分页参数契约。
- 未改变项目成本汇总、分类汇总及金额守恒计算。
- 未执行 DDL/DML/Migration/upgrade/downgrade，未连接业务 PostgreSQL。
- 未新增 ORM、数据库表、索引或 RLS。
- 未改变 B1/B2/B3 授权状态。
- 未新增任何写操作；台账保持只读。
