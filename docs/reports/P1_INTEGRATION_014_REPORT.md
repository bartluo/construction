# P1-INTEGRATION-014 工程变更与工程资料档案双向证据联动实施报告

## 一、基线

- 用户指定基线：`d1b48d641e73609e929560692f3be753d0109193`
- 执行前已执行 `git fetch origin --prune`；确认当前分支为 `main`，工作区干净，本地 `HEAD` 与 `origin/main` 均等于 `d1b48d641e73609e929560692f3be753d0109193`。远程未前进，实际基线即上述 SHA。
- 实施前核对了 `apps/api/app/modules/change.py`、`apps/api/app/modules/document.py`、`apps/api/app/api/document.py`、`apps/api/app/main.py`、`apps/web/src/app/(app)/changes/`、`apps/web/src/app/(app)/documents/`、`apps/web/src/lib/change-api.ts`、`apps/web/src/lib/api-client.ts` 及对应测试，未臆造模型或字段。
- 未重复实施 P1-INTEGRATION-013 已完成的施工日志联动；013 的资料↔施工日志只读 Lookup 范式（锁内取快照、释放锁后跨模块查询）被复用为设计参考。

## 二、提交

- 功能提交 SHA：`232cca4cc9bce18b30af0e0ba5a2b585ccb77dd6`
- 功能提交信息：`feat(integration): link change records with project documents`
- 功能提交已推送：`d1b48d6..232cca4 main -> main`
- 报告提交：本文件所在提交，信息为 `docs(reports): add change document integration report`。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_014_REPORT.md` 为准；自引用 SHA 无法写入其自身文件，交付回复中提供实际值。

## 三、修改文件清单

功能提交包含 18 个文件，1641 行新增、20 行删除：

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/change.py` | 新增只读摘要模型 `DocumentAttachmentSummary`、`DocumentChangeBrief` 与 `DocumentRecordLookup` 协议；`ChangeDetail` 新增 `documents`；`change_detail` 重构为锁内取快照、出锁后调用资料 Lookup 组装资料摘要；新增 `list_document_change_briefs`（锁内纯本地按 `AttachmentRef.document_id` 反向过滤，按提出日期与编号排序，深拷贝） |
| `apps/api/app/modules/document.py` | 新增只读模型 `DocumentChangeLink` 与 `DocumentChangeLookup` 协议；构造器新增 `change_lookup`；新增 `document_change_records`（锁内取资料快照、出锁调用变更 Lookup、深拷贝并按项目过滤；Lookup 未装配抛 `BusinessRuleError` 明确失败） |
| `apps/api/app/main.py` | 新增 `build_change_document_lookup(app)`（变更侧只读资料摘要，`NotFoundError` → `None`）与 `build_document_change_lookup(app)`（资料侧反向摘要）；在 `create_app()` 中双向装配，两 Lookup 互不回调 |
| `apps/api/app/api/document.py` | 新增 `GET /projects/{project_id}/documents/{document_id}/change-records`，返回引用该资料的工程变更摘要 |
| `apps/api/tests/test_document_change_link.py` | 新增 19 项真实 InMemory 仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/change-api.ts` | 新增 `DocumentAttachmentSummary` 类型；`ChangeDetail` 新增 `documents` |
| `apps/web/src/lib/api-client.ts` | 新增 `DocumentChangeLink` 类型与 `getDocumentChangeRecords` |
| `apps/web/src/app/(app)/changes/document-evidence.tsx` | 新增 `ChangeDocumentEvidenceCard`（变更详情关联资料只读卡片，含空状态、加载失败、资料不可用与资料详情跳转） |
| `apps/web/src/app/(app)/changes/sections.tsx` | 归档分区新增「变更关联资料」区：选择工程变更、深链缺失提示、关联资料卡片 |
| `apps/web/src/app/(app)/changes/types.ts` | `SectionProps` 增加 `focusChangeId` |
| `apps/web/src/app/(app)/changes/changes-workspace.tsx` | 支持 `?projectId=&changeId=` 深链：锁定项目、定位「关联资料与归档」并选中变更；项目切换清理深链焦点与旧数据 |
| `apps/web/src/app/(app)/documents/change-evidence.tsx` | 新增 `SourceChangeCard`（资料详情关联变更只读卡片，支持多条、空状态、查询失败、变更详情跳转） |
| `apps/web/src/app/(app)/documents/sections.tsx` | 「资料关联证据」区新增「关联工程变更」卡片 |
| `apps/web/src/app/(app)/documents/documents-workspace.tsx` | 项目切换时同批清空 `data`，避免新项目首帧把旧项目资料当作新项目数据渲染并触发跨项目查询 |
| `apps/web/tests/components/change-document-link.test.tsx` | 新增 17 项前端专项测试 |
| `apps/web/tests/components/changes-workspace.test.tsx` | 补充 `getChangeDetail` mock 与 `documents` 字段，隔离新增数据源 |
| `apps/web/tests/components/documents-workspace.test.tsx` | 补充 `getDocumentChangeRecords` mock 默认值 |
| `apps/web/tests/components/document-site-log-link.test.tsx` | 补充 `getDocumentChangeRecords` mock 默认值 |

本报告另新增 `docs/reports/P1_INTEGRATION_014_REPORT.md`。

## 四、双向查询和锁安全设计

本阶段不新增附件关系，完全复用既有 `ChangeRecord.attachments`（`AttachmentRef` / `AttachmentInput`，通过 `document_id` 引用 `DocumentRecord`）。

- 变更侧资料摘要：`InMemoryChangeRepository.change_detail` 在 `_lock` 内只取变更深拷贝（含 events、cost_links），释放锁后调用装配的资料 Lookup `get_document(project_id, document_id)`。资料不存在或不属于当前项目时返回 `available=False`，不填充分类、状态、归档、附件数量，前端明确展示不可用，不伪造信息。
- 资料侧反向查询：`InMemoryDocumentRepository.document_change_records` 在 `_lock` 内取资料快照（不存在抛 `NotFoundError`），释放锁后调用变更 Lookup `list_document_change_briefs(project_id, document_id)`。该 Lookup 在变更仓储锁内纯本地按 `ref.document_id == document_id and change.project_id == project_id` 过滤，按 `(proposed_on, code)` 排序并深拷贝，全程不回调资料仓储。
- 锁安全：两个 Lookup 互不回调，不存在双仓储锁嵌套。变更仓储锁内不调用资料仓储，资料仓储锁内不调用变更仓储；均在各自锁内取快照、释放锁后执行跨模块 Lookup。
- Lookup 不可用：资料侧 `change_lookup is None` 抛 `BusinessRuleError("工程变更反向查询不可用：未装配关联工程变更查询")`（明确失败，不伪装成无关联）；变更侧 `document_lookup is None` 时资料摘要标记为 `available=False`。
- 项目隔离：两向查询均以请求 `project_id` 限定，不扫描其他项目再过滤。`list_document_change_briefs` 在变更仓储内只遍历本项目的变更字典。
- 只读：所有查询为只读，不修改工程变更或资料档案记录，不审批、不归档、不修改合同/成本/结算/支付。返回摘要全部 `model_copy(deep=True)`，不泄漏仓储内部可变对象。
- 不按文本推断：反向关联只依据 `AttachmentRef.document_id`，不使用标题、日期、文件名等文本。
- 复用项目归属校验：变更新增附件时的 `document_id` 项目归属由既有 `build_change_link_resolver` 的 document 分支校验（不存在的资料返回 404），未重复实现。

## 五、专项与模块测试

后端（`apps/api`，真实 InMemory 仓储 + 真实 `create_app()`）：

| 命令范围 | 结果 |
| --- | --- |
| `tests/test_document_change_link.py` | 19 passed |
| `test_change` + `test_document` + `test_site_log_document_link` + `test_document_change_link` | 111 passed |
| 后端全量（排除 3 项环境依赖用例，见下） | 833 passed，0 failed |

专项 19 项覆盖：同项目变更引用资料、变更详情返回资料摘要、资料反向查询单条变更、一资料多变更、一变更多资料、替换附件后旧关联消失、移除附件后反向关联消失、不存在资料引用拒绝、跨项目资料引用拒绝（404）、跨项目反向查询隔离、未关联资料不进入结果、查询不修改原始记录、深拷贝保护、Lookup 不可用明确失败、并发读写不死锁（8 线程）、不按文本/日期/名称推断，以及附件未变更时保留关联、反向查询只调用一次快照 Lookup。

前端（`apps/web`）：

| 命令 | 结果 |
| --- | --- |
| `vitest run tests/components/change-document-link.test.tsx` | 17 passed |
| `vitest run`（全量） | 392 passed，1 项与本次改动无关的既有并行计时抖动失败（见第六节） |
| `tsc --noEmit` | 退出码 0 |
| `eslint .` | 退出码 0 |
| `next build`（先删除 `.next`） | 退出码 0，`Compiled successfully` |

前端 17 项覆盖：变更详情单份资料字段、多份资料顺序、无关联空状态、加载失败、资料不可用、资料跳转、切换变更丢弃旧请求、深链定位、深链目标不存在提示、移除附件后最新状态；资料详情关联变更字段、一资料多变更、变更跳转、空状态、查询失败、项目切换只查当前项目、旧项目迟到结果不污染。

## 六、全量测试说明

- 后端全量 833 passed、0 failed，排除 3 项环境依赖用例（见第九节）。
- 前端全量首次运行 392 passed / 1 failed（`testing-workspace.test.tsx` 项目切换用例）；第二次 392 passed / 1 failed（`site-logs-workspace.test.tsx` 默认分区用例）。两次失败均为不同文件、不同用例，单独运行该文件均通过。
- 为确认非本次改动引入，使用 `git stash -u` 临时回到基线 `d1b48d6` 运行前端全量，同样出现 392/1 的并行计时抖动失败（`changes-workspace.test.tsx` 默认分区用例）。恢复改动后重跑一致。结论：全量并行下的单项计时抖动为既有问题，非本阶段引入，且未出现在本次改动的任何测试中。功能提交后的 GitHub Actions `frontend-ci` 结果为最终依据（见第八节）。

## 七、静态检查

- `ruff check app tests`：All checks passed。
- `mypy app`：无问题（exit 0，58 个源文件）。

## 八、GitHub Actions

功能提交 `232cca4cc9bce18b30af0e0ba5a2b585ccb77dd6` 触发两个工作流：

| 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | 50568411303 | success | `api-test` success、`worker-test` success、`compose-validate` success |
| frontend-ci | 50568411305 | success | `web-check` success |

报告提交仅修改 `docs/`，而 `backend.yml`、`frontend.yml` 均按 `apps/api/**`、`apps/worker/**`、`apps/web/**` 路径过滤，因此报告提交不触发 CI，属预期行为而非跳过验证；代码验证以上述功能提交的 Run 为准。

## 九、数据库边界

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration 或业务数据库表/字段。
- 未执行任何 DDL/DML，未连接业务数据库执行写操作。
- 未修改工程变更审批状态机，未自动审批、归档或确认变更，未自动修改合同金额、成本、结算或支付。
- 未修改现有附件的业务含义，未新增资料 `change_id` 单值字段，未新增第二套附件关系。
- 未修改 GD-06、GD-07、G0、B1/B2/B3 授权状态，未回滚既有迁移或历史代码。
- 本地无 PostgreSQL/Redis，以下 3 项环境依赖用例未执行并按任务要求排除：`tests/test_b1_database.py`、`tests/test_infra_connections.py`、`tests/test_health.py::test_readiness_checks_real_dependencies`。CI 在带容器环境下运行完整测试。

## 十、未完成事项和限制

- 关联在页面加载/刷新时反映最新状态；按要求未引入实时推送或轮询。
- 变更详情的资料摘要来自装配的资料 Lookup；若 Lookup 未装配，资料条目显示为不可用而非空关联，便于区分「无关联」与「查询不可用」。
- 前端全量并行运行存在既有单项计时抖动（非本阶段引入），以 CI 结果为准。
