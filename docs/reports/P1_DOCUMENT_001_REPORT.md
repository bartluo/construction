# P1-DOCUMENT-001 工程资料与档案管理模块 交付报告

| 项目 | 内容 |
| --- | --- |
| 任务编号 | P1-DOCUMENT-001 |
| 基线提交 | `d021c27d4e488d75ddf940f0ac42bd912340cfb3` |
| 交付提交 | `25115ec2d3b0ff1a9c82fdc4bcfbe026deb95f74` |
| 阶段提交 | D1 `95f80d4`、D3 `f9a1287`、D4 `1b48306`、D5 `25115ec` |
| 分支 | `main` |
| 存储 | 内存仓储 `InMemoryDocumentRepository`（进程内，重启即丢失） |
| 改动规模 | 18 个文件，9042 行新增 |

## 1. 交付范围

### 1.1 后端 API

前缀 `/api/v1/projects/{project_id}/documents`，统一成功信封 `{ data, request_id }`，列表附 `page`。异常映射：`NotFoundError`→404、`ConflictError`→409、`BusinessRuleError`→422。

| 分组 | 方法与路径 |
| --- | --- |
| 分类 | `GET /categories`、`POST /categories`、`PATCH /categories/{id}`、`POST /categories/{id}/disable` |
| 目录 | `GET /directories`、`POST /directories`、`PATCH /directories/{id}`、`POST /directories/{id}/disable` |
| 档案 | `GET ""`、`POST ""`、`GET /events`、`GET /{document_id}`、`PATCH /{document_id}` |
| 状态机 | `POST /{document_id}/submit`、`/review`、`/approve`、`/reject`、`/void`、`/archive` |
| 文件版本 | `POST /files/upload`、`GET /files/download`、`GET /{document_id}/versions` |
| 收文 | `GET /incoming`、`POST /incoming`、`POST /incoming/{id}/receive`、`/return` |
| 发文 | `GET /outgoing`、`POST /outgoing`、`POST /outgoing/{id}/acknowledge`、`/void` |
| 借阅 | `GET /borrows`、`POST /borrows`、`POST /borrows/{id}/approve`、`/reject`、`/cancel`、`/lend`、`/return` |
| 归档 | `GET /archives`、`GET /archives/completeness`、`GET /archives/{archive_id}`、`POST /{document_id}/archive-check` |
| 移交 | `GET /transfers`、`POST /transfers`、`POST /transfers/{id}/hand-over`、`/receive` |
| 检索/统计（D5） | `POST /search`、`GET /statistics`、`GET /warnings`、`GET /{document_id}/links` |

静态路径（`/events`、`/incoming`、`/outgoing`、`/borrows`、`/archives`、`/transfers`、`/files/upload`、`/files/download`、`/search`、`/statistics`、`/warnings`）均注册在 `GET /{document_id}` 之前，避免被路径参数吞掉。

### 1.2 前端 12 个分区

`资料总览`、`资料分类与目录`、`资料档案`、`文件版本管理`、`资料审批`、`收文管理`、`发文管理`、`资料借阅`、`资料归档`、`资料移交`、`资料检索`、`统计与预警`。

全部经 `@/lib/api-client` 调用，页面具备加载/空态/错误/重试、二次确认、防重复提交（`saving` 统一禁用）、编辑失败保留表单、按钮状态与后端状态机一致。

### 1.3 状态机

```
draft → submitted → reviewing → approved → archived
  │         │            │
  │         └→ rejected →(重新提交)
  └→ voided（必须填写作废原因）
```

- 资料：`draft→submitted/voided`、`submitted→reviewing/rejected/voided`、`reviewing→approved/rejected`、`approved→archived/voided`、`rejected→submitted/voided`、`archived/voided` 为终态。
- 收文：`registered→received/returned`。
- 发文：`draft→issued/voided`、`issued→acknowledged/voided`。
- 借阅：`requested→approved/rejected/cancelled`、`approved→lent/cancelled`、`lent→returned`。
- 移交：`draft→handed_over/voided`、`handed_over→received`。
- 非法流转由后端 `_require_transition` 阻断并返回 422，前端按钮同步禁用。

### 1.4 归档与移交口径

- 归档检查项 4 项：`approved`（状态已审批/已归档）、`version`（存在文件版本）、`files`（附件全部落盘且 storage_key 非空）、`category`（已归属分类）。
- 缺失即 `failed` 并回显 `missing_keys`；全部通过时同锁内 `locked=True`、写 `archived_at`、资料转 `archived`。
- 归档后禁止新增文件版本、禁止作废；审批通过后仍可补齐归档所需文件。
- 移交清单为**快照**：只接受已归档资料，条目固化编号/名称/版本号/附件数，后续资料变更不影响清单。
- `completeness_rate` 仅作内部管理指标，接口说明中已注明不代表法定档案验收结论。

### 1.5 检索、统计与预警（D5）

- 检索条件：关键字（名称/编号/编码/描述）、分类、状态、密级、责任部门、主题词、资料日期区间、是否有跨模块关联；条件之间为“且”，`extra="forbid"` 拒绝未知字段。
- 统计：按状态（7 类）与分类汇总，另计借阅逾期、收文待签收、发文待确认、已审批未归档、版本附件总数、归档完整率。
- 预警：`borrow_overdue`（critical）、`incoming_unreceived`（warning）、`outgoing_unacknowledged`（info）、`approved_unarchived`（warning）、`document_without_version`（warning）。
- 跨模块只读关联：WBS 任务、分包单位、质量问题、安全问题、设备档案、劳务人员、采购订单。资料侧只保存外键，名称经 `build_document_link_resolver` 调用各模块 `get_*` 只读查询回显；记录不存在或不属于当前项目时创建/更新资料直接 422；上游记录消失时 `document_links` 返回 `exists=false`，资料本身不被删除或改写。

## 2. 存储边界

- 仅使用 `InMemoryDocumentRepository`（`threading.RLock`、校验与写入同锁原子、返回深拷贝、按项目隔离、事件只追加、幂等键按 scope 去重）。
- 文件字节复用既有 `app/infrastructure/storage`（`build_storage(backend, root)`），元数据与字节分离；上传走 `application/json` + base64（仓库未安装 python-multipart，未新增依赖），落盘失败即返回错误，不伪造上传成功。
- 未引入 ORM、Alembic、任何 DDL/DML。

## 3. 验证结果

| 检查项 | 命令 | 结果 |
| --- | --- | --- |
| 资料专项测试 | `pytest tests/test_document.py` | 48 passed（分类目录/档案/状态机 19、文件版本 7、收发文与借阅 4、归档移交 9、检索统计关联 7、跨阶段隔离 2） |
| 后端全量 | `pytest`（排除未授权的 `test_b1_database.py`） | 23 个文件、434 passed |
| Ruff | `ruff check app tests` | All checks passed |
| Mypy | `mypy app` | Success: no issues found |
| 前端测试 | `vitest run` | 21 个文件、236 passed（资料工作台 26 项） |
| TypeScript | `tsc --noEmit` | 无错误 |
| ESLint | `next lint` | No ESLint warnings or errors |
| 构建 | `next build` | 成功 |
| Worker | `ruff check` + `pytest` | 通过，3 passed |
| Compose | `docker compose config --quiet` | 通过 |
| CI（backend） | GitHub Actions Run `49830283848` | 成功：api-test、worker-test、compose-validate |
| CI（frontend） | GitHub Actions Run `49830283779` | 成功 |

上述 CI 运行对应代码提交 `25115ec`。报告提交 `3c60d5d` 仅修改 `docs/reports/**`，不在两个工作流的 `paths` 过滤范围内（仅 `apps/api/**`、`apps/worker/**`、`apps/web/**` 触发），因此不会产生新的运行。

## 4. 已知限制

1. 数据保存在进程内存，服务重启即丢失；未接入数据库，符合当前治理状态（ORM/Alembic/DDL/DML = NOT AUTHORIZED）。
2. 演示操作人（`operator` 字段）仅为留痕文本，不代表真实身份认证；未接入鉴权与权限体系。
3. 未安装 `python-multipart`，上传采用 JSON + base64，单文件大小受请求体限制，未做分片或断点续传。
4. 归档完整性检查为内部管理校验，不构成法定档案验收；完整率不能对外声明为合规结论。
5. 跨模块关联仅做存在性与项目归属校验，不校验业务语义（例如 WBS 任务是否已完工）。
6. 检索为内存全表过滤，无全文索引与相关性排序，结果按资料编码排序。
7. 预警为请求时计算，无定时任务与推送通道（Worker 未接入资料模块）。

## 5. 治理状态

| 项 | 状态 |
| --- | --- |
| GD-06 | DEFER |
| GD-07 | HOLD |
| G0 | HOLD |
| B1 / B2 / B3 | NOT AUTHORIZED |
| ORM / Alembic / DDL / DML | NOT AUTHORIZED |

本模块未触发上述任何被冻结或未授权的能力：无数据库迁移、无生产数据写入、无鉴权体系改动、无外部服务调用。
