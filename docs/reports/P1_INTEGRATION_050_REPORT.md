# P1-INTEGRATION-050：实际成本综合明细台账导出 交付报告

- 基线：main `59d8434f3aff35fbf652bb855b8f63c8bed93479`
- 功能提交：`527154c feat(actual-cost): export filtered project cost ledger`
- 功能修正提交：`3613327 fix(actual-cost): mark project, generated time and filters in ledger export CSV`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-050 delivery report`）
- 性质：为实际成本综合明细台账增加按当前筛选条件导出全量明细的只读能力；不改 045—049 已验收口径。

---

## 一、API 设计及复用的查询逻辑

新增只读导出接口：

```
GET /api/v1/projects/{project_id}/actual-costs/cost-ledger/export
```

- 查询参数与台账完全一致：`category`、`date_from`、`date_to`、`wbs_task_id`、`allocation_status`、`valid_status`、`keyword`。
- **不接受 `page` / `page_size`**，导出始终返回符合筛选条件的全部明细。
- 响应：`200 text/csv; charset=utf-8`，`Content-Disposition: attachment; filename="project-cost-ledger-{project_id}.csv"`，附响应头 `X-Export-Row-Count`、`X-Export-Generated-At`。
- 实现：`ActualCostService.export_cost_ledger()` **直接调用既有 `project_cost_ledger()` 且不传分页参数**，复用同一套筛选、排序、汇总与守恒计算逻辑，未复制任何成本统计规则。
- 未新增数据库表、ORM、Migration 或任何写接口；导出过程不修改业务记录。
- 校验：沿用台账的类别 / 分配状态 / 有效状态校验，并在导出侧补充 `date_from` / `date_to` 必须是合法 `YYYY-MM-DD` 的校验（非法参数返回 422，不改变台账既有查询口径）。

## 二、导出字段定义

CSV 列顺序（表头固定）：

| # | 列名 | 来源字段 | 说明 |
| --- | --- | --- | --- |
| 1 | 成本类别 | `category_label` | 材料费 / 人工费 / 专业分包费 |
| 2 | 业务日期 | `business_date` | 业务日期（YYYY-MM-DD） |
| 3 | 来源编号 | `source_code` | 施工日志号 / 支出编号等 |
| 4 | 来源名称 | `source_name` | 来源名称 |
| 5 | 金额 | `amount` | 后端 Decimal 两位小数字符串（`f"{amount:.2f}"`） |
| 6 | WBS任务编码 | `wbs_task_code` | 未分配为空 |
| 7 | WBS任务名称 | `wbs_task_name` | 未分配为空 |
| 8 | 分配状态 | `allocation_status_label` | 已分配 / 未分配 |
| 9 | 有效状态 | `valid_status_label` | 有效 / 来源已变更，不计入有效成本 / 已冲正… / 支出已更正，按更正后金额 |
| 10 | 是否计入有效成本 | `counted` | 是 / 否 |
| 11 | 原始来源凭据 | `source_reference` | 原始来源凭据 |
| 12 | 来源记录ID | `source_record_id` | 来源记录唯一 ID |

说明：
- 状态列使用后端返回的标签文本，**来源已变更、已冲正、已更正三者文本互不相同，不会被合并为同一类**。
- 导出文件顶部以 `# ` 开头的元信息行明确标记**项目标识、生成时间、当前筛选条件、导出记录数**（Excel 可直接打开，中文正常）；响应头同时提供 `X-Export-Generated-At`、`X-Export-Row-Count`，文件名为 `project-cost-ledger-{projectId}.csv`。
- 金额直接使用后端 Decimal 的两位小数字符串，未使用浮点重新计算。

## 三、全量筛选结果保证机制

- 导出接口不传 `page` / `page_size`，`project_cost_ledger()` 返回的 `lines` 即筛选后的全量有序明细（与 `total_lines` 等长）。
- 前端**不通过循环请求所有分页拼接文件**，只发一次导出请求；导出请求只携带 `filters`（不含分页字段），因此不受当前页码、每页条数影响。
- 导出不会改变当前台账的汇总、分类汇总、守恒核对与金额；这些值仍来自后端返回值，不在前端重新累计。
- 导出失败（如超过上限、网络/校验错误）返回错误并明确提示，不生成不完整文件、不展示成功。

## 四、文件编码和金额精度处理

- 编码：服务端生成 `utf-8` 字节流并在开头写入 UTF-8 BOM（`\ufeff`），Excel 打开中文不乱码；响应 `charset=utf-8`。
- CSV 转义：使用 Python 标准库 `csv.writer`（`lineterminator="\r\n"`），字段按 RFC 4180 规则自动加引号转义，未引入任何大型文件处理依赖。
- 金额精度：直接取后端 `Decimal` 并以两位小数格式化（`ROUND_HALF_UP` 已在后端统一），不使用浮点运算。
- 前端通过 `Blob` + `URL.createObjectURL` 触发下载，`a.download` 使用服务端文件名（`project-cost-ledger-{projectId}.csv`）。

## 五、数据量上限及处理方式

- 定义导出上限 `LEDGER_EXPORT_MAX_ROWS = 20000`。
- 超过上限时抛出 `BusinessRuleError`（HTTP 422），错误信息明确说明「导出记录数 N 超过导出上限 20000，请缩小筛选条件后重试」，**不静默截断、不返回不完整文件**。
- 导出在全量读取后一次性序列化，内存占用与筛选结果条数线性相关，上限用于控制单次导出的内存峰值。

## 六、前端交互

- 台账头部新增「导出筛选结果」按钮；导出中按钮禁用并显示「导出中…」，防止重复点击。
- 导出成功后展示「已导出 N 条记录」；空结果显示「当前筛选条件下没有可导出的记录，已仅导出表头 CSV」。
- 导出失败展示「台账导出失败：{原因}」。
- 项目切换时清空导出状态并递增导出请求序号，旧项目迟到响应被丢弃，不会在新项目界面展示旧项目导出结果。
- 导出不改变当前台账数据、分页与筛选状态。

## 七、测试数量与结果

### 后端（`tests/test_actual_cost_ledger_export_050.py`，18 passed）

覆盖任务书 13 项要求（部分参数化）：

1. 三类成本均能正确导出
2. 多页数据完整导出（含忽略 `page`/`page_size`）
3. 所有筛选参数正确生效（类别、日期、分配状态、关键字）
4. WBS 任务筛选正确
5. 已分配与未分配记录正确
6. 来源已变更记录状态正确
7. 已冲正与已更正记录状态正确
8. 金额精度不丢失
9. 中文 CSV 使用正确编码（UTF-8 BOM、文件名、Content-Disposition）
10. 空结果导出行为明确（仅表头、`X-Export-Row-Count: 0`）
11. 非法筛选参数正确拒绝（category / allocation_status / valid_status / date_from）
12. 导出操作不修改业务数据
13. 超过导出上限时明确报错（422，不截断）
14. 元信息行标记项目标识、生成时间、筛选条件与导出记录数

- 后端实际成本系列回归（050 导出 + 048 台账 + 047/046/045/044/043 + 成本树）：`141 passed`（元信息修正后 048+050 回归 `40 passed`）
- `ruff check app tests`：通过
- `mypy app`：通过

### 前端

- 台账专项 `tests/components/project-cost-ledger.test.tsx`：`48 passed`（原 38 + 新增 10 项导出测试）
  - 覆盖：导出按钮与加载状态、导出参数与当前筛选一致且不含分页、不受当前页码影响、不受每页条数影响、导出失败提示、防止重复点击、项目切换后旧导出请求失效、空结果提示、CSV 文件名与下载行为、导出不改变当前台账状态。
- API Client `tests/api-client.test.ts`：`8 passed`（原 6 + 新增 2 项导出序列化与错误解析）
- 前端全量 Vitest：`47 files / 853 tests passed`（基线 841 + 新增 12）
- ESLint：通过（exit 0）
- TypeScript `tsc --noEmit`：通过（exit 0）
- Next.js 生产构建：`next build` 成功（exit 0）

## 八、CI 运行编号及 Job 结论

| Run | Workflow | 提交 | 结论 | Job 结论 |
| --- | --- | --- | --- | --- |
| 53157778914 | backend-ci | `527154c` | success | api-test: success、worker-test: success、compose-validate: success |
| 53157778838 | frontend-ci | `527154c` | success | web-check: success |
| 53158695605 | backend-ci | `3613327` | success | api-test: success、worker-test: success、compose-validate: success |

说明：功能提交 `527154c` 推送后，补充了 CSV 顶部元信息行（项目标识 / 生成时间 / 筛选条件 / 导出记录数）并追加修正提交 `3613327`；该修正仅涉及后端文件，触发 backend-ci `53158695605` 并通过，前端代码未变化。

## 九、数据库与授权边界确认

- 未连接业务 PostgreSQL；未执行任何 DDL、DML、Migration、upgrade 或 downgrade。
- 未新增 ORM、数据库表、索引或 RLS。
- 未改变 B1/B2/B3 授权状态。
- 未改变 045—049 已验收业务口径；未修改已关闭任务的历史报告。
- 导出为纯只读查询，不产生任何写入；测试均通过真实 `create_app()` + `TestClient` 调用验证，未伪造结果。
