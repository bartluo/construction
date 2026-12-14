# P1-QUALITY-001 工程质量管理模块交付报告

## 1. 基本信息

| 项 | 内容 |
| --- | --- |
| 任务编号 | P1-QUALITY-001 |
| 模块 | 工程质量管理 |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | main |
| 开发基线 | `70cdb2efcdaae8b8db02e008d47171776b03cc4b` |
| 开工前远程 HEAD | `70cdb2efcdaae8b8db02e008d47171776b03cc4b`（`git fetch origin --prune` 确认，无新提交） |
| 最终 HEAD（功能提交） | `ebebe34673ce0480331d243c5e1f1b8b2560f518`（已推送 origin/main） |
| 交付方式 | 进程内存存储，无数据库、无 ORM、无迁移 |

## 2. 功能完成清单

九大功能块全部落地，业务闭环为：质量标准 → 检验批 → 质量检查 → 质量问题 → 整改通知 → 整改处理 → 复查验收 → 质量档案 → 质量统计。

1. **质量标准与检查项目**：新增、编辑、查询、停用；检查项目按分类维护名称、检查方法、检查标准、验收要求；支持版本号与「发布新版本」（复制或替换检查项目，旧版本进入 `version_history`）；按专业（building/structure/mep/decoration/municipal/other）、分部工程、分项工程分类与筛选；标准停用后不能用于新建检验批；检验批在创建时对引用标准做快照（编号 + 版本 + 检查项目），标准后续停用或升级不影响历史记录。
2. **检验批管理**：编号 `QLT-YYYYMMDD-NNNN` 自动生成且唯一；关联项目、WBS 任务、分部分项、施工部位、施工班组、施工单位、监理单位、施工日期；携带检查项目快照；状态机 草稿 → 待检查 → 检查中 → 待验收 → 合格/不合格；已验收（待验收及以后）的检验批禁止直接修改原始记录。
3. **质量检查**：支持日常、专项、工序、材料四类检查；逐项记录合格/不合格/不适用；记录检查人员、检查时间、施工部位与检查说明；附件仅提供数据存储接口（只落内存，不接外部文件系统）；检查记录必须指向检验批；提交后为不可覆盖的追加记录，重复提交同一检验批会生成新的历史记录而不会改写旧记录。
4. **质量问题管理**：编号 `QIS-YYYYMMDD-NNNN`；含类型、严重程度、发现时间、发现位置；关联检验批、检查记录、WBS 任务；等级 一般/较严重/严重；状态 待整改/整改中/待复查/已关闭/已升级；含责任单位、责任人、整改期限与附件接口；已关闭问题不得删除（仅待整改且无整改记录的问题可删）。
5. **整改通知与处理**：按质量问题生成整改通知并指定责任单位、责任人、期限、整改要求与整改措施；责任人提交整改完成申请并记录整改说明、完成时间、整改结果；`mark-overdue` 按自然日自动标记逾期并联动问题升级；支持退回与重新整改；整改事件历史只追加；同一问题存在进行中整改任务时拒绝重复生成（409）。
6. **复查验收**：整改提交后进入复查；记录复查人员、复查日期、结果（通过/不通过）与必填意见；通过后关闭质量问题；不通过则退回整改并允许重新生成整改任务；不允许绕过整改直接关闭不合格问题；重复复查追加为独立记录，不覆盖历史，全部并入问题时间线。
7. **材料质量检查**：关联既有物料档案（只读查询），记录材料名称、规格、批次、供应来源、进场数量、合格证与检测报告编号；结果 待检/合格/不合格；不合格记录禁止改为合格；可转为质量问题进入整改闭环；不修改物料库存，不访问采购数据。
8. **质量验收记录**：支持分项/分部/单位工程验收，含验收人员、验收日期、结果、意见与遗留问题，并关联检验批；未完成必要检验批检查（未合格）不得直接验收通过；不合格验收要求填写意见与遗留问题并保留整改关联。前端与 API 均明确提示不替代法定工程验收手续。
9. **质量统计与总览**：检验批总数/合格/不合格/未完成、检查次数、问题总数/待整改/整改中/待复查/已关闭/已升级、逾期整改数、整改完成率、复查通过率、材料检查与验收汇总，以及按专业、施工部位、责任单位的分组统计和按月质量问题趋势。全部由后端计算，前端不构造业务数据。

## 3. API 清单

前缀：`/api/v1/projects/{project_id}/quality`，统一响应信封 `{ data, request_id }`。

| 分组 | 方法与路径 |
| --- | --- |
| 总览/统计/档案 | `GET /overview`、`GET /statistics?month=`、`GET /archive` |
| 质量标准 | `GET /standards`、`POST /standards`、`GET /standards/{id}`、`PATCH /standards/{id}`、`POST /standards/{id}/disable`、`POST /standards/{id}/versions` |
| 检验批 | `GET /lots`、`POST /lots`、`GET /lots/{id}`、`PATCH /lots/{id}`、`POST /lots/{id}/status`、`DELETE /lots/{id}` |
| 质量检查 | `GET /checks`、`POST /checks`、`GET /checks/{id}` |
| 质量问题 | `GET /issues`、`POST /issues`、`GET /issues/{id}`、`PATCH /issues/{id}`、`DELETE /issues/{id}`、`POST /issues/{id}/escalate`、`GET /issues/{id}/timeline`、`POST /issues/{id}/rectifications`、`POST /issues/{id}/reviews` |
| 整改 | `GET /rectifications`、`POST /rectifications/mark-overdue`、`GET /rectifications/{id}`、`POST /rectifications/{id}/submit`、`POST /rectifications/{id}/return` |
| 复查 | `GET /reviews` |
| 材料质量检查 | `GET /material-checks`、`POST /material-checks`、`GET /material-checks/{id}`、`PATCH /material-checks/{id}`、`POST /material-checks/{id}/result`、`POST /material-checks/{id}/convert` |
| 工程验收 | `GET /acceptances`、`POST /acceptances`、`GET /acceptances/{id}` |

## 4. 页面清单

路由 `/quality`（`PermissionGate` 权限码 `quality:lot:read`），12 个分区：

| 分区 | 主要能力 |
| --- | --- |
| 质量管理总览 | 后端统计卡片、待办计数、内存存储提示 |
| 质量标准 | 列表/筛选、新增、编辑、发布新版本、停用二次确认 |
| 检验批管理 | 新增、详情（检查项目与检查结果）、状态动作二次确认、删除确认 |
| 质量检查 | 按检验批发起检查、逐项结果录入、详情 |
| 质量问题 | 登记、详情（完整整改时间线）、等级调整、升级、删除确认、WBS 关联信息 |
| 整改通知 | 从候选问题生成整改通知，含责任单位/责任人/期限/要求/措施 |
| 整改处理 | 标记逾期、提交整改完成、退回整改 |
| 复查验收 | 待复查问题、提交复查（意见必填）、复查历史 |
| 材料质量检查 | 物料档案关联、结果登记、转质量问题确认 |
| 工程质量验收 | 层级验收、检验批多选、合格前置校验、详情 |
| 质量统计 | 月份筛选、专业/部位/责任单位统计表、月度趋势 |
| 质量档案 | 类型与关键字查询 |

公共交互：所有页面接入真实 API；加载态、空状态、错误提示与重试；项目切换时清空旧数据并回到总览后重新加载；重要操作经 `ConfirmDialog` 二次确认；写操作由 `savingRef` 做在途互斥，防重复提交；页面顶部固定展示「演示界面 · 内存存储，服务重启后丢失」。

## 5. Repository 实现

- 接口：`QualityRepository`（Protocol，`apps/api/app/modules/quality.py`），覆盖标准、检验批、检查、问题、整改、复查、材料检查、验收、档案、统计、总览共 40 余个方法。
- 实现：`InMemoryQualityRepository`，按项目隔离分桶（`dict[project_id][entity_id]`），单把 `RLock` 保护编号生成、状态流转与全部写入。
- 编号：`_next_code(project_id, kind)` 在锁内生成 `PREFIX-YYYYMMDD-NNNN`，删除不复用。
- 历史：模块级泛型 `_push[T]` 追加状态事件与整改/复查事件，不做就地改写。
- 跨模块：构造时注入只读查询 `wbs_lookup`、`material_lookup`，由 `main.py` 绑定到 `app.state.task_repository` 与 `app.state.materials_repository`；`_require_wbs`/`_require_material` 将上游 `NotFoundError` 转为 `BusinessRuleError`（422）。不访问物料/采购/成本存储的写路径。
- 依赖注入：`app.state.quality_repository`，路由通过 `RepositoryDep` 获取。
- 校验顺序：全部业务校验先于写入；失败不产生部分数据；关键创建操作支持 `idempotency_key` 幂等。

## 6. 核心状态机

检验批（`_LOT_TRANSITIONS` 白名单，其余跳转一律拒绝）：

```
draft ──submit──> pending_inspection ──start_inspection──> inspecting
   ──submit_for_acceptance──> pending_acceptance ──accept──> qualified
                                                 └──reject──> unqualified
```

- `pending_acceptance` / `qualified` / `unqualified` 为锁定态，禁止修改原始记录。
- 提交验收要求存在检查记录且覆盖全部检查项目。

质量问题：

```
pending_rectification ──生成整改──> rectifying ──整改提交──> pending_review
      ──复查通过──> closed
      ──复查不通过──> rectifying（active_rectification_id 清空，可重新生成整改）
逾期未整改 ──自动/手动 mark-overdue──> escalated
```

整改：`pending → processing → submitted →（passed | failed | returned | overdue）`；进行中集合为 `pending/processing/submitted/returned/overdue`，存在时拒绝重复生成（409）。

材料质量检查：`pending → qualified | unqualified`，`unqualified` 不可回退为 `qualified`。

复查：仅当问题为 `pending_review` 且其活动整改为 `submitted` 时可提交；结果为追加记录。

## 7. 自动化测试结果

后端（`apps/api`，venv）：

| 门 | 命令 | 结果 |
| --- | --- | --- |
| Ruff | `python -m ruff check .` | All checks passed |
| Mypy | `python -m mypy app` | Success: no issues found in 36 source files |
| Pytest（质量） | `python -m pytest tests/test_quality.py` | 25 passed |
| Pytest（全量回归） | `python -m pytest --ignore=tests/test_b1_database.py` | 218 passed, 0 failed, 0 skipped |

`tests/test_quality.py` 覆盖授权要求的 22 项：标准增改停用与版本、检验批增改与编号唯一、检查项目完整性、检查记录与结果、提交后不可覆盖、问题登记与等级校验、问题关联 WBS、整改通知生成、重复整改任务保护、整改提交与退回、逾期计算、复查通过关闭、复查不通过退回、重复复查不覆盖、材料质量检查、不合格材料禁止合格、验收前置条件、统计正确性、项目隔离、并发编号唯一、失败无部分写入、状态机非法跳转保护。

前端（`apps/web`）：

| 门 | 命令 | 结果 |
| --- | --- | --- |
| TypeScript | `npx tsc --noEmit` | 通过 |
| ESLint | `npx eslint src tests` | 通过 |
| Vitest | `npx vitest run` | 15 files / 126 tests passed（含 `tests/components/quality-workspace.test.tsx` 13 项） |
| 生产构建 | `npx next build` | 成功，`/quality` 17.3 kB / First Load JS 147 kB |

前端质量测试覆盖：总览统计与内存提示、加载失败与重试、项目切换清空重载、检验批详情检查项与状态动作二次确认、问题登记与必填校验、问题详情整改时间线与 WBS 关联、重复提交只发一次请求、复查意见必填与提交、复查历史展示、整改处理列表。

## 8. GitHub Actions

提交 `ebebe34673ce0480331d243c5e1f1b8b2560f518` 推送后触发，真实结果如下：

| Workflow | Run ID | Job | 结果 |
| --- | --- | --- | --- |
| backend-ci | 49299554806 | api-test（Install / Ruff / Mypy / Pytest） | success（1m19s） |
| backend-ci | 49299554806 | worker-test（Ruff / Pytest worker） | success（33s） |
| backend-ci | 49299554806 | compose-validate | success（5s） |
| frontend-ci | 49299554748 | web-check（ESLint / TypeScript / Vitest / Next.js build） | success（1m49s） |

两个 workflow 的 `conclusion` 均为 `success`。未删除测试、未降低标准、未跳过 Job、未修改 CI 规则。唯一注解为 GitHub 自身的 Node.js 20 弃用提示，不影响结果。

## 9. 变更文件

新增：

- `apps/api/app/modules/quality.py`
- `apps/api/app/api/quality.py`
- `apps/api/tests/test_quality.py`
- `apps/web/src/app/(app)/quality/page.tsx`
- `apps/web/src/app/(app)/quality/quality-workspace.tsx`
- `apps/web/src/app/(app)/quality/types.tsx`
- `apps/web/src/app/(app)/quality/overview-sections.tsx`
- `apps/web/src/app/(app)/quality/standards-lots-sections.tsx`
- `apps/web/src/app/(app)/quality/checks-issues-sections.tsx`
- `apps/web/src/app/(app)/quality/rectification-sections.tsx`
- `apps/web/src/app/(app)/quality/material-acceptance-sections.tsx`
- `apps/web/tests/components/quality-workspace.test.tsx`

修改：

- `apps/api/app/main.py`：注册 `quality_router`，装配 `InMemoryQualityRepository`（注入 WBS/物料只读查询）
- `apps/web/src/lib/api-client.ts`：质量模块类型与 API 函数
- `apps/web/src/lib/permissions/codes.ts`：新增 `quality:*` 权限码
- `apps/web/src/lib/navigation/menu.ts`：新增「质量管理」菜单项

未修改任何既有模块的领域逻辑、测试或 CI 配置。

## 10. 已知限制

1. 数据仅存于进程内存，服务重启即全部丢失；无持久化。
2. 无正式身份认证与审批授权，操作人字段由前端传值，仅用于记录。
3. 附件只保存元数据（名称、说明等），不接对象存储或外部文件系统。
4. 与 WBS、物料为只读关联，依赖其现有 API；上游记录删除后，历史质量记录保留原 ID 并标注「信息不可用」。
5. 逾期标记为按需触发（`mark-overdue`），未接入后台定时任务。
6. 验收记录仅为业务记录，不替代法定工程验收手续。
7. 前端项目选择器一次性拉取前 100 个项目，未做分页。

## 11. 数据库治理状态

| 治理项 | 状态 |
| --- | --- |
| GD-06 | DEFER |
| GD-07 | HOLD |
| G0 / Design Gate | HOLD |
| B1 / B2 / B3 | NOT AUTHORIZED |
| ORM / Alembic | NOT AUTHORIZED |
| DDL / DML | NOT AUTHORIZED |

本阶段未连接本地业务 PostgreSQL，未访问既有九张业务表，未新增 SQLAlchemy ORM，未新增或修改 Alembic Migration，未执行任何 DDL/DML/upgrade/downgrade，未修改 RLS、数据库角色与权限，未替换 InMemory Repository，未删除或回滚历史 migration，也未向采购、成本、物料、后勤表写入任何质量数据。
