# P1-INTEGRATION-049：实际成本综合明细台账前端分页 交付报告

- 基线：main `22ee7b9d3136f5bb0c86ca4830aa0519d705e115`
- 功能提交：`d0a6c75 feat(actual-cost): add server-side ledger pagination`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-049 delivery report`）
- 性质：前端服务端分页交互与 API Client 参数传递；不重做后端成本计算，不改变 045/046/047/048 已验收口径。

---

## 一、修改文件

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/cost/project-cost-ledger-panel.tsx` | +105/-7 | 新增页码/每页条数状态、分页控制区、回到第一页逻辑、越界页收敛、loading 保留数据 |
| `apps/web/tests/components/project-cost-ledger.test.tsx` | +261 | 新增 12 项分页专项测试，并更新 2 处清空筛选断言 |
| `apps/web/tests/api-client.test.ts` | +60 | 新增分页参数序列化与筛选共存、未传分页参数不附加的测试 |

未修改后端业务代码、未修改数据库结构、未新增写操作。

---

## 二、分页交互

- 默认第一页、默认每页 20 条；每页条数提供 10、20、50 三种选择。
- 分页控制区展示：当前页码 / 总页数、总记录数、每页条数选择、上一页、下一页。
- 切换项目、任何筛选条件变化（类别 / 日期起止 / WBS 任务 / 分配状态 / 有效状态 / 关键字）、切换每页条数，均自动回到第一页。
- 清空筛选后回到第一页并恢复完整查询。
- 第一页禁用上一页、最后一页禁用下一页；空数据展示「第 1 / 1 页」「共 0 条」，上一页/下一页均禁用。
- 请求失败保留错误提示与重试入口，重试后恢复。
- 连续快速翻页使用请求序号丢弃过期响应，旧响应不覆盖最新页面。
- 加载中保留上一次结果用于分页区渲染，避免翻页时控件消失。
- 总记录数变化导致当前页越界时自动收敛到最后一页。
- 分页只影响明细展示；项目综合实际成本、分类汇总、已分配/未分配汇总与守恒状态始终来自后端完整数据返回值，不在前端重新累计。

---

## 三、API 参数

- `getProjectCostLedger(projectId, query)` 序列化 `page` 与 `page_size`（仅当值存在时附加），并保留既有筛选参数 `category`、`date_from`、`date_to`、`wbs_task_id`、`allocation_status`、`valid_status`、`keyword`。
- 面板请求始终成对传递 `page` 与 `page_size`，满足后端「同时提供或同时省略」契约，不会只传其中一个。
- 未传分页参数时不附加 `page`/`page_size`。

---

## 四、测试数量与结果

### 前端

- 048/049 台账专项：`28 passed`（原 16 项 + 新增 12 项分页测试）
  - 新增覆盖：首次加载 `page=1,page_size=20`；上一页/下一页参数；切换每页条数回第一页；类别/日期/WBS/分配状态/有效状态/关键字后回第一页；清空筛选回第一页；最后一页禁用下一页；第一页禁用上一页；空数据；连续快速翻页迟到响应隔离；分页切换汇总与守恒保持后端值；项目切换页码与旧数据清空；失败重试恢复。
- API Client 测试：`6 passed`（新增 2 项分页序列化）
- 前端全量：`47 files / 831 tests passed`（基线 817 + 新增 14）
- ESLint：通过（exit 0，无 error/warning）
- TypeScript：`tsc --noEmit` 通过（exit 0）
- Next.js 构建：`next build` 成功（exit 0）

### 后端

- 实际成本回归（048 分页专项 + 047/046/045/044/043 + 成本树）：`124 passed`
- 未修改后端代码，既有分页契约保持通过。

---

## 五、CI 运行编号与 Job 结论

功能提交 `d0a6c75`：

| Run | Workflow | 结论 | Job |
| --- | --- | --- | --- |
| 53148253630 | frontend-ci | success | web-check: success |

- 本次仅修改 `apps/web/**`，未触发 backend-ci；最近一次 backend-ci `53144409998`（`6f1ff74`）为 success，后端代码未变更。

---

## 六、边界确认

- 未修改数据库结构，未连接业务 PostgreSQL，未执行 DDL/DML/migration/upgrade/downgrade。
- 未新增 ORM、数据库表、索引、RLS，未改变 B1/B2/B3 授权状态。
- 未修改 045、046、047、048 已验收业务口径；未改变材料、人工费、专业分包费统计口径；未改变 WBS 归属与未分配成本处理规则。
- 未引入导出、批量修改、删除等新功能；台账保持只读。
