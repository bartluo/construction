# P1-INTEGRATION-013 工程资料档案与施工日志证据联动实施报告

## 一、基线

- 用户指定基线：`0a2ed75c85a74cfefdb3f71633befb00654382dc`
- 执行前已执行 `git fetch origin --prune`；确认本地 `HEAD`、`origin/main` 与指定基线一致，分支为 `main`，工作区干净，实际基线即上述 SHA。
- 实施前核对了 `apps/api/app/modules/document.py`、`apps/api/app/modules/site_log.py`、`apps/api/app/main.py`、`apps/api/app/api/document.py`、`apps/web/src/app/(app)/documents/`、`apps/web/src/app/(app)/site-logs/` 及对应 API Client、类型与测试，未臆造模型或字段。

## 二、提交

- 功能提交 SHA：`7cb296e440f0175fe412065b361c2405e3959659`
- 功能提交信息：`feat(integration): link project documents with site logs`
- 功能提交已推送：`0a2ed75..7cb296e main -> main`
- 报告提交：本文件所在提交，信息为 `docs(reports): add document site log integration report`。报告提交 SHA 以推送后 `git log -1 --format=%H -- docs/reports/P1_INTEGRATION_013_REPORT.md` 为准；自引用 SHA 无法写入其自身文件，交付回复中提供实际值。

## 三、修改文件清单

功能提交包含 15 个文件，1466 行新增、8 行删除：

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/document.py` | `DocumentInput`、`DocumentPatch`、`DocumentRecord` 新增可选 `site_log_id`；新增只读摘要模型 `DocumentSiteLogBrief`、`SiteLogDocumentLink`；新增 `SiteLogBriefLookup`、`DocumentSiteLogLookup` 协议；`create_document` / `update_document` 锁外校验施工日志；新增 `list_site_log_documents`（反向摘要）与 `document_site_log`（来源日志） |
| `apps/api/app/modules/site_log.py` | `SiteLogDetail` 新增只读 `documents`；新增 `DocumentSummaryLookup` 协议；`_detail()` 按 `document_id` 去重并深拷贝 |
| `apps/api/app/main.py` | 新增 `build_document_site_log_lookup(app)`（资料侧只读校验施工日志，取原始日志快照）、`_site_log_content_summary(log)`、`build_site_log_document_lookup(app)`（施工日志反向只读摘要）；在 `create_app()` 中双向装配 |
| `apps/api/app/api/document.py` | 新增 `GET /projects/{project_id}/documents/{document_id}/site-log`，返回资料关联的来源施工日志摘要（未关联返回 `data: null`） |
| `apps/api/tests/test_site_log_document_link.py` | 新增 15 项真实 InMemory 仓储 + 真实 `create_app()` 专项测试 |
| `apps/web/src/lib/api-client.ts` | `DocumentRecord` 增加 `site_log_id`；`DocumentInput` 支持 `site_log_id`；新增 `DocumentSiteLogBrief`、`SiteLogDocumentSummary` 类型与 `getDocumentSiteLog` |
| `apps/web/src/lib/site-log-api.ts` | 重新导出 `SiteLogDocumentSummary`；`SiteLogDetail` 增加 `documents` |
| `apps/web/src/app/(app)/documents/site-log-evidence.tsx` | 新增 `useSiteLogOptions`（仅当前项目日志）与 `SourceSiteLogCard`（来源施工日志只读卡片，含空状态、加载失败与深链跳转） |
| `apps/web/src/app/(app)/documents/sections.tsx` | 资料新增/编辑表单新增「来源施工日志」选择（回显、解除）；列表新增来源施工日志列与跳转；新增「资料关联证据」区展示来源施工日志；选项加载失败展示真实错误 |
| `apps/web/src/app/(app)/documents/documents-workspace.tsx` | 支持 `?projectId=&documentId=` 深链：锁定项目、定位「资料档案」并选中资料；区分首次赋值与真实项目切换 |
| `apps/web/src/app/(app)/documents/types.ts` | `SectionProps` 增加 `focusDocumentId` |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 施工日志详情新增「关联工程资料」只读区域：单条/多条、明确空状态、真实加载错误与无关联区分、跳转资料详情 |
| `apps/web/tests/components/document-site-log-link.test.tsx` | 新增 16 项前端专项测试 |
| `apps/web/tests/components/documents-workspace.test.tsx` | 补充 `getDocumentSiteLog`、`listSiteLogs` mock 与 `site_log_id` 字段，隔离新增数据源 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 适配新增「关联工程资料」只读区域 |

本报告另新增 `docs/reports/P1_INTEGRATION_013_REPORT.md`。

## 四、关联模型和查询设计

- 现有工程资料档案模块无独立「资料关联」实体；最合理的关联对象是既有的 `DocumentRecord`（资料档案）。它已具备 WBS、质量记录、设备记录、劳务记录等显式证据外键模式，本阶段仅在其上增加可选的 `site_log_id`，未新增业务实体，未改动分类、目录、版本、借阅、移交等结构。
- **选择单条关联的原因**：现有 `DocumentRecord` 的全部证据关联（`wbs_task_id`、`quality_record_id`、`equipment_record_id`、`labor_record_id`）均为单值外键，仓储与前端表单也按单值设计；若改为多值需重构既有证据模型与全部关联表单。为保持设计一致，本阶段采用单条关联，因此「一份资料关联多条日志」在当前模型下不支持；反向「一条日志关联多份资料」为天然支持的多对一关系。
- 创建：`DocumentInput.site_log_id` 可选，未传时行为与原有完全一致（`site_log_id=None`）。
- 编辑：`DocumentPatch` 新增 `site_log_id`；显式传入 `null` 表示解除关联，传入新 id 表示替换，未传该字段保持原关联不变（`model_fields_set` 判定）。这是本阶段对 `DocumentPatch` 唯一的字段扩展，未重构其余链接字段。
- 校验：施工日志必须存在且属于当前项目；资料记录必须属于当前项目。跨项目、不存在、Lookup 不可用均抛出 `BusinessRuleError`（422）明确拒绝。
- 反向摘要：施工日志详情 `documents` 仅按显式 `site_log_id` 精确匹配，并以请求项目的 `project_id` 隔离，不使用日期、标题、地点、文件名或自由文本推断。
- 摘要字段全部来自现有模型：
  - 施工日志侧 `documents`：`document_id`、`code`、`doc_number`、`name`、`category_name`、`status`、`attachment_count`、`attachment_name`、`archived_date`、`created_at`。
  - 资料侧 `document_site_log`：`log_id`、`log_no`、`log_date`、`construction_location`、`content_summary`、`project_id`；`content_summary` 取日志 `overview`，为空时取首条 `work_items.content`，截断 200 字符。
- 查询为只读：不审批、不归档、不移交、不修改档案状态、不修改施工日志、除既有编号规则外不产生任何业务副作用。

## 五、跨仓储锁安全设计

- `main.py` 装配两个只读 Lookup：
  - `build_document_site_log_lookup(app)`：资料侧校验施工日志时遍历 `site_log_repository.list_raw_logs(project_id)` 取原始日志快照，不调用会触发详情组装与反向回调的 `get_log`/`detail`。
  - `build_site_log_document_lookup(app)`：施工日志侧反向摘要调用资料仓储的纯本地只读方法 `list_site_log_documents`。
- 不允许双仓储锁嵌套：
  - 资料 `create_document` / `update_document` 先调用 `_site_log_brief`（本仓储锁之外）取得施工日志快照，再进入资料 `_lock` 写入；资料锁内不调用任何施工日志 Lookup。
  - 施工日志 `_detail()` 在 SiteLog 锁内取本地日志深拷贝，释放锁后调用资料 Lookup；Lookup 内部只持有资料锁，且全程纯本地读取，不回调施工日志详情。
  - 资料 `document_site_log` 在锁内只读取 `site_log_id`，释放锁后再调用 Lookup。
- 所有返回摘要均经 `model_copy(deep=True)` 深拷贝，调用方修改返回值不会污染仓储内部状态。
- Lookup 不可用（`None`）时，创建或修改关联抛出 `BusinessRuleError("施工日志校验不可用，无法关联施工日志")`，明确失败而非静默忽略。

## 六、专项与模块测试

后端（`apps/api`，真实 InMemory 仓储 + 真实 `create_app()`）：

| 命令范围 | 结果 |
| --- | --- |
| `tests/test_site_log_document_link.py` | 15 passed |
| `test_site_log_document_link` + `test_document` + `test_site_log` + `test_site_log_subcontract_link` + `test_equipment_site_log_link` | 172 passed |
| 后端全量（排除 3 项环境依赖用例，见下） | 814 passed，0 failed |

专项 15 项覆盖：同项目关联、施工日志反向查询、单值关联在多条日志间迁移（替代不支持的「一资料多日志」）、一条日志关联多份资料、多项目隔离、未关联资料不进入摘要、不存在日志拒绝、跨项目拒绝、修改关联后旧摘要消失/新摘要出现、解除关联后摘要消失、查询不修改原始资料、深拷贝保护、Lookup 不可用拒绝建立关联、并发读写不死锁（8 线程）、不按日期/标题/地点/文件名推断。

前端（`apps/web`）：

| 命令 | 结果 |
| --- | --- |
| `vitest run tests/components/document-site-log-link.test.tsx` | 16 passed |
| `vitest run`（全量） | 376 passed |
| `tsc --noEmit` | 退出码 0 |
| `eslint .` | 退出码 0 |
| `next build`（先删除 `.next`） | 退出码 0，生产构建成功 |

前端 16 项覆盖：创建关联、编辑回显、解除关联、资料列表来源日志跳转、选项加载失败真实错误、项目切换隔离、资料详情来源日志展示、未关联空状态、来源日志加载失败、资料深链定位、深链不存在提示、施工日志单条/多条资料展示、空状态、加载失败、施工日志深链定位。

## 七、静态检查

- `ruff check app tests`：All checks passed。
- `mypy app`：无问题（exit 0）。

## 八、GitHub Actions

功能提交 `7cb296e440f0175fe412065b361c2405e3959659` 触发两个工作流：

| 工作流 | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | 50564534751 | success | `api-test` success、`worker-test` success、`compose-validate` success |
| frontend-ci | 50564534825 | success | `web-check` success |

上述结果为功能提交 `7cb296e440f0175fe412065b361c2405e3959659` 的 CI。报告提交仅修改 `docs/`，而 `backend.yml`、`frontend.yml` 均按 `apps/api/**`、`apps/worker/**`、`apps/web/**` 路径过滤，因此报告提交不会触发 CI，属预期行为而非跳过验证；代码验证以上述功能提交的 Run 为准。

## 九、数据库边界

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration 或业务数据库表。
- 未执行任何 DDL/DML，未连接业务数据库执行写操作。
- 未自动审批、归档或移交资料，未修改档案状态，未修改施工日志，除既有编号规则外无业务副作用。
- 本地无 PostgreSQL/Redis，以下 3 项环境依赖用例未执行并按任务要求排除：`tests/test_b1_database.py`、`tests/test_infra_connections.py`、`tests/test_health.py::test_readiness_checks_real_dependencies`。CI 在带容器环境下运行完整测试。

## 十、未完成事项和限制

- 「一份资料关联多条施工日志」因既有模型为单值外键而不支持，已在第四节说明原因并保持与既有证据关联一致的设计。
- 资料编辑表单沿用既有单值选择模式，未引入多选控件。
- 关联变更后，资料列表与施工日志详情在下次加载时反映最新摘要；未引入实时推送或轮询。
