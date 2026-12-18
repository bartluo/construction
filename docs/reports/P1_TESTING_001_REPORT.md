# P1-TESTING-001 工程试验与检测管理模块交付报告

## 1. 实施基线与提交

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `3ab5270a9707c2a700213082270a155c50df1416` |
| 基线核对 | `git fetch origin --prune` 后本地 HEAD 与 `origin/main` 一致 |
| 功能提交（完整 SHA） | `bea085a8aaa977499467cbdefa9262c2ae8829b3` |
| 功能提交短 SHA | `bea085a` |
| 功能提交信息 | `feat(testing): add construction testing and inspection management` |
| 功能提交推送后 `origin/main` HEAD | `bea085a8aaa977499467cbdefa9262c2ae8829b3` |
| 报告文件 | `docs/reports/P1_TESTING_001_REPORT.md`，在功能提交后单独提交 |

推送为 `3ab5270..bea085a  main -> main` 快进更新；开发前、暂存前、提交前均复核远程 HEAD，没有覆盖、回退或重写任何他人提交。本报告文件不计入功能提交的文件变更统计。

## 2. 文件变更

功能提交共 **11 个文件**，**6411 行新增、0 行删除**。

| 文件 | 变更 | 新增行 |
| --- | --- | ---: |
| `apps/api/app/modules/testing.py` | 新增：领域模型、DTO、Repository Protocol、InMemory Repository、Service、统计、状态机、跨模块只读 lookup | 2023 |
| `apps/api/app/api/testing.py` | 新增：32 个 FastAPI 路由与统一响应信封 | 428 |
| `apps/api/app/main.py` | 修改：注册路由、装配 Service 与只读 lookup | 23 |
| `apps/api/tests/test_testing.py` | 新增：后端 20 项专项测试 | 558 |
| `apps/web/src/lib/testing-api.ts` | 新增：前端类型与 API 客户端 | 700 |
| `apps/web/src/app/(app)/testing/page.tsx` | 新增：`/testing` 页面与权限门禁 | 16 |
| `apps/web/src/app/(app)/testing/sections.tsx` | 新增：12 个业务分区组件 | 1863 |
| `apps/web/src/app/(app)/testing/testing-workspace.tsx` | 新增：工作台状态、项目切换、筛选、加载/错误/重试、防重复提交 | 316 |
| `apps/web/src/lib/navigation/menu.ts` | 修改：新增“试验检测”菜单 | 6 |
| `apps/web/src/lib/permissions/codes.ts` | 修改：新增试验检测权限码 | 23 |
| `apps/web/tests/components/testing-workspace.test.tsx` | 新增：前端 Vitest 组件测试 | 455 |

未新增 ORM 模型、Alembic 迁移、业务数据库表、DDL/DML，也未连接业务 PostgreSQL 执行写入。

## 3. 后端 API

路由前缀：`/api/v1/testing/{project_id}`。共 **32 个 API**，统一使用 `build_envelope` 返回 `{ data, page?, request_id? }`；`NotFoundError` → 404，`ConflictError` → 409，`BusinessRuleError` / 请求校验错误 → 422。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/{project_id}/statistics` | 统计分析 |
| GET / POST | `/{project_id}/plans` | 检测计划列表 / 创建 |
| GET / PATCH | `/{project_id}/plans/{plan_id}` | 计划详情 / 编辑 |
| POST | `/{project_id}/plans/{plan_id}/cancel` | 取消计划 |
| GET / POST | `/{project_id}/categories` | 检测项目分类列表 / 创建 |
| PATCH | `/{project_id}/categories/{category_id}` | 编辑分类 |
| GET / POST | `/{project_id}/standards` | 检测标准列表 / 创建 |
| PATCH | `/{project_id}/standards/{standard_id}` | 编辑标准 |
| GET / POST | `/{project_id}/samples` | 取样记录列表 / 创建 |
| GET / PATCH | `/{project_id}/samples/{sample_id}` | 取样详情 / 编辑 |
| POST | `/{project_id}/samples/{sample_id}/advance` | 样品状态流转（目标状态 query 参数） |
| GET / POST | `/{project_id}/orders` | 送检委托列表 / 创建 |
| GET / PATCH | `/{project_id}/orders/{order_id}` | 委托详情 / 编辑 |
| POST | `/{project_id}/orders/{order_id}/advance` | 委托状态流转（目标状态 query 参数） |
| GET / POST | `/{project_id}/reports` | 检测报告列表 / 登记 |
| GET / PATCH | `/{project_id}/reports/{report_id}` | 报告详情 / 编辑 |
| GET / POST | `/{project_id}/nonconformities` | 不合格记录列表 / 创建 |
| GET / PATCH | `/{project_id}/nonconformities/{nc_id}` | 不合格详情 / 编辑 |
| POST | `/{project_id}/nonconformities/start-recheck` | 启动复检 |
| POST | `/{project_id}/nonconformities/close` | 闭环不合格 |

## 4. 前端 12 个分区

`/testing` 使用 `PermissionGate` 与 `PERMISSIONS.TESTING_VIEW` 门禁，提供项目切换、筛选、分页、加载态、空态、错误态、重试及写操作防重复提交。12 个分区全部实现并可导航：

1. 试验检测总览
2. 检测计划
3. 检测项目与标准
4. 取样管理
5. 送检委托
6. 检测过程跟踪
7. 检测报告
8. 检测结果登记
9. 不合格检测处理
10. 复检与闭环
11. 检测档案
12. 统计分析

检测机构资质与第三方机构信息仅记录用户提供的内容，不自动声称已完成官方核验；模块作为项目内部试验检测管理工具，不替代具有资质的第三方检测机构，未编造检测结果，未录入报告不视为合格。

## 5. 核心业务闭环

- **检测计划**：计划项目与请求项目一致性校验；可取消；分类与检测标准独立维护。
- **取样编号唯一**：`SMP-NNNN` 项目内唯一，并发安全（见第 7 节并发测试）。
- **状态机**：样品 `draft → sampled → submitted → testing → reported`；委托 `draft → submitted → testing → reported`；另有 `cancelled` / `returned`，`returned → submitted` 允许。重复目标状态返回 409，非法流转返回 422。事件只追加不覆盖。
- **送检委托**：委托创建时关联样品；跨项目样品拒绝关联；取消委托不删除历史事件。
- **检测报告**：报告登记后与查询一致；`ReportConclusion = pass / fail / undetermined`；`undetermined` 不计入合格率（合格率仅基于 `pass + fail`）。
- **Decimal 精度**：结果统一 `Decimal(str(value))` + `ROUND_HALF_UP`，结果 3 位、数量 2 位；负数、非法数值、布尔值拒绝；不使用浮点数计算。
- **不合格闭环**：`open → rechecking → closed`；不合格记录可关联质量问题（只读并校验项目归属）。
- **统计口径**：`TestStage = no_data / planned / sampled / submitted / testing / reported / failed`；统计来自真实记录，区分没有数据、未检测、检测中、检测失败；报告缺失不伪装成合格。
- **项目隔离**：每个项目独立 bucket，Repository 先校验项目存在；跨项目样品 / 报告 / 质量问题关联返回 404 或 422。
- **附件隔离**：附件随样品 / 委托 / 报告隔离在各自项目内。
- **跨模块只读**：项目、WBS、物料、采购批次、施工日志、质量问题、资料档案关联均为只读 lookup 且校验项目归属；不修改上游模块，不自动扣减库存、不改物料采购验收、不自动关闭质量问题、不改 WBS 进度。

## 6. 验证与质量门禁

### 6.1 后端

| 检查 | 结果 |
| --- | --- |
| 后端专项 pytest：`tests/test_testing.py` | **20 passed**；JUnit `tests=20, failures=0, errors=0, skipped=0` |
| 后端全量 pytest（忽略 `tests/test_b1_database.py`） | **562 passed**；JUnit `tests=562, failures=0, errors=0` |
| Ruff：`python -m ruff check app tests` | `All checks passed!` |
| Mypy：`python -m mypy app` | `Success: no issues found in 58 source files` |

本地全量测试仅有 FastAPI/Starlette 依赖弃用提示，不影响结论。`tests/test_b1_database.py` 按现有后端 CI 口径继续忽略，因为 B1 数据库实现未授权。

后端专项 20 项覆盖：检测计划 CRUD；检测项目分类及筛选；取样编号唯一性；取样记录项目隔离；送检委托创建与样品关联；跨项目样品拒绝关联；合法状态流转；非法状态流转拒绝；重复提交拦截；检测报告登记与查询一致；Decimal 精度与舍入；负数 / 非法数值 / 布尔值拒绝；检测结果无法判定不得计入合格；不合格记录创建及复检闭环；报告缺失不得伪装成合格；关联质量问题项目隔离；附件项目隔离；统计数据与真实记录一致；取消委托不删除历史事件；并发生成取样编号与委托编号唯一。

### 6.2 前端

| 检查 | 结果 |
| --- | --- |
| 前端专项 Vitest：`tests/components/testing-workspace.test.tsx` | **12 passed** |
| 前端全量 Vitest | **26 test files passed，291 tests passed** |
| ESLint：`pnpm lint` | 无 ESLint warnings or errors |
| TypeScript：`pnpm typecheck` | 无错误 |
| Next.js production build | 编译成功；生成 27 个静态页面；`/testing` 路由已生成 |

前端专项 12 项覆盖：12 分区导航、项目切换、创建计划、取样与送检、状态流转、报告录入、不合格处理、复检闭环、统计展示、加载失败与重试、防重复提交。前端全量测试中存在既有 `materials` / `quality` 测试的 React `act(...)` 警告，均非失败且不属于本模块。本地首次生产构建因既有 `.next/standalone` 缓存目录 `EPERM` 失败；清理被忽略的构建缓存后重新构建成功，CI 全新检出环境构建也成功。

## 7. GitHub Actions 真实验证

两个 workflow 均由功能提交 `bea085a8aaa977499467cbdefa9262c2ae8829b3` 触发，真实启动并完成；未出现付款或额度不足导致的 `CI BLOCKED`。

| Workflow | Run ID | 结论 | 关键步骤 | URL |
| --- | ---: | --- | --- | --- |
| `backend-ci` | `50088787807` | **success** | Ruff、Mypy、Pytest（未授权数据库实现）、worker-test、compose-validate | https://github.com/bartluo/construction/actions/runs/50088787807 |
| `frontend-ci` | `50088787965` | **success** | ESLint、TypeScript、Vitest、Next.js production build | https://github.com/bartluo/construction/actions/runs/50088787965 |

`backend-ci` 的 `api-test` Job ID `154429062957`（Ruff、Mypy、Pytest 不含数据库实现均 success）；`compose-validate` Job ID `154429063803` success；`worker-test` Job ID `154429063819`（Ruff、Pytest worker）success。`frontend-ci` 的 `web-check` Job ID `154429064004`（ESLint、TypeScript、Vitest、Next.js production build）success。CI 有 Node.js 20 被运行时强制升级到 Node.js 24 的既有弃用注释，本次运行结论仍为 success。

## 8. 治理边界与限制

### 8.1 数据库治理

- 继续使用 InMemory Repository；试验检测数据仅运行时有效，服务重启即丢失。
- 未新增 ORM、Alembic migration、业务数据库表、DDL 或 DML。
- 未连接业务 PostgreSQL，未执行写操作，未恢复数据库实施。
- 治理状态保持不变：GD-06=`DEFER`，GD-07=`HOLD`，G0=`HOLD`，B1/B2/B3=`NOT AUTHORIZED`，ORM/Alembic=`NOT AUTHORIZED`，DDL/DML=`NOT AUTHORIZED`。

### 8.2 身份与授权治理

- 系统没有正式身份上下文；操作人固定标注为“未建立身份”，未伪造检测人员、审核人、审批人、授权或电子签名。
- 检测机构资质仅记录用户提供的信息，不自动声称已完成官方核验；检测结果必须由用户录入或来自委托机构，未录入报告不得视为合格。
- 本模块是项目内部试验检测管理工具，不替代具有资质的第三方检测机构；未编造检测结果。
- 页面权限码只用于现有前端门禁，不构成正式授权能力。

### 8.3 业务口径限制

- 取样不自动扣减物料库存。
- 检测报告不自动改变物料库存或采购验收结果。
- 不合格处理不自动关闭质量问题，不修改 WBS 进度。
- 不自动生成未授权的正式验收结论，不虚构第三方机构资质或法定检测报告。
- WBS、物料、采购批次、施工日志、质量问题、资料档案关联只读取并校验项目归属，不修改上游模块。
- 未修改任何已验收模块的业务状态机。

## 9. 结论

P1-TESTING-001 的后端领域模型、32 个 API、状态机、统计、前端 `/testing` 工作台 12 分区、后端 20 项与前端 12 项测试及全部门禁均已完成并通过本地与 GitHub Actions 真实验证。功能提交已快进推送至 `main`；数据库持久化与正式身份 / 第三方资质核验仍按既有治理状态保留，不作为本次实施范围。

---

## 10. FIX-01：编号唯一性与检测报告完整性修复

### 10.1 修复范围

FIX-01 针对 P1-TESTING-001 功能提交后发现的三个完整性缺口：

- **FIX-01A 项目内编号唯一性**：`plan_no` / `sample_no` / `order_no` / `report_no` 必须在同一项目内唯一。自动生成编号必须唯一；手动指定编号创建与 PATCH 修改都必须唯一性校验；冲突返回 HTTP 409；不同项目允许相同编号；所有校验与写入在同一个 `RLock` 临界区内完成；冲突时不得产生部分写入或追加错误事件；编号统一去首尾空格后按不区分大小写比较（`_normalize_no`），查询与创建使用同一规则。
- **FIX-01B 检测报告复核状态保护**：普通创建报告只能生成 `pending` 状态；创建请求传入 `review_status="reviewed"` 必须拒绝（422）；普通 PATCH 不得修改 `review_status`；不得把 pending 伪造成 reviewed；已 reviewed 报告禁止普通 PATCH 修改；未虚构复核人 / 审核人 / 电子签名 / 审批身份；未建立正式复核授权流程前报告保持 pending。
- **FIX-01C 检测报告判定一致性**：整体 `pass` 必须同时满足参数列表非空、每个参数有有效检测数值、每个参数结论均为 pass；任一参数 fail 时整体不得为 pass；存在 undetermined / 缺失数值 / 空参数列表时不得整体 pass；整体 undetermined 不计入合格；创建时校验完整报告；PATCH 对合并后的完整报告重新校验，不能只校验本次提交字段；校验失败原子拒绝；保持 Decimal 与 `ROUND_HALF_UP` 数值规则。

### 10.2 修复实现

新增辅助方法（`apps/api/app/modules/testing.py`）：

- `_normalize_no(value)`：统一编号比较规则，去首尾空格后不区分大小写。
- `_ensure_unique_no(bucket, attr, no, exclude_id=None)`：在项目内校验编号唯一，冲突抛 `ConflictError`（HTTP 409）；必须在持有 `RLock` 的临界区内调用，与写入共享同一把锁。
- `_validate_report_consistency(parameters, conclusion)`：整体判定与参数判定一致性校验。

接入点：`create_plan` / `update_plan`、`create_sample` / `update_sample`、`create_order` / `update_order`、`create_report` / `update_report`。其中 `create_report` 额外校验 `review_status="reviewed"` 拒绝；`update_report` 额外校验 `review_status` 不得出现在 PATCH 中，并对合并后的完整报告重新校验一致性（原子拒绝，先校验后写入，失败不落盘）。`update_report` 的参数转换同时修复了 PATCH 传入原始 dict 参数时 `ReportParameter` 构造的兼容性问题。

### 10.3 修复前后行为差异

| 场景 | 修复前 | 修复后 |
| --- | --- | --- |
| 手动创建重复编号 | 静默允许，产生重复编号 | HTTP 409 |
| PATCH 修改为已存在编号 | 静默允许 | HTTP 409 |
| 不同项目相同编号 | 允许（项目隔离） | 允许（项目隔离，保持不变） |
| 并发创建相同手动编号 | 可能产生多个重复 | 恰好一个成功，其余 409 |
| 创建报告传 `review_status=reviewed` | 静默接受并标记已复核 | HTTP 422 拒绝 |
| PATCH 传 `review_status` | 可修改复核状态 | HTTP 422 拒绝 |
| 已 reviewed 报告 PATCH | 可修改 | HTTP 422 拒绝 |
| 整体 pass 但参数 fail / undetermined / 缺失 / 空 | 允许 | HTTP 422 拒绝 |
| PATCH 改参数致整体不一致 | 可能留下部分修改 | HTTP 422，原子拒绝，报告完全不变 |
| PATCH 传入 dict 参数 | 构造 `ReportParameter` 失败 | 正常规范化处理 |

### 10.4 FIX-01 专项测试

新增 `apps/api/tests/test_testing_fix01.py`，使用真实 FastAPI TestClient + InMemory Repository（非 Mock 业务替代），共 **25 项**：

- **FIX-01A（9 项）**：手动重复 plan/sample/order/report 编号 409；PATCH 计划/报告到已存在编号 409；不同项目相同编号成功；并发创建相同手动编号仅一个成功；冲突后记录与事件保持不变；自动生成编号并发唯一。
- **FIX-01B（6 项）**：创建传 reviewed 拒绝；创建默认 pending；PATCH 传 reviewed 拒绝；PATCH 其他字段不改变复核状态；已 reviewed 记录 PATCH 拒绝；非法请求后报告数据与事件不变。
- **FIX-01C（9 项）**：全参数 pass 且有值整体 pass 成功；参数 fail / undetermined / 缺失值 / 空列表而整体 pass 拒绝；有 fail 参数整体 fail 成功；PATCH 改参数为 fail / undetermined 而整体 pass 拒绝；非法 PATCH 后原报告完全不变。

### 10.5 本地验证结果（本次 FIX-01 实际执行）

| 检查 | 结果 |
| --- | --- |
| 后端专项 pytest `tests/test_testing_fix01.py` | **25 passed** |
| 后端专项 pytest `tests/test_testing.py`（既有） | **20 passed**（适配判定一致性规则） |
| 后端全量 pytest（忽略 `tests/test_b1_database.py`） | **584 passed**（本地排除 3 个依赖真实 Postgres/Redis 服务的环境测试） |
| Ruff：`ruff check app tests` | `All checks passed!` |
| Mypy：`mypy app` | `Success: no issues found in 58 source files` |
| 前端专项 Vitest `testing-workspace.test.tsx` | **12 passed** |
| 前端全量 Vitest | **26 files passed，291 tests passed** |
| ESLint | 无 warnings or errors |
| TypeScript `tsc --noEmit` | 无错误 |
| Next.js production build | 编译成功，`/testing` 路由生成 |

本地 3 个环境依赖测试（`test_readiness_checks_real_dependencies`、`test_real_postgresql_select_one`、`test_real_redis_ping_and_roundtrip`）因本机未启动本地 Postgres/Redis 服务而无法运行；这些测试由 CI 提供真实服务执行（见 10.6），非代码失败。

### 10.6 GitHub Actions 真实验证（本次 FIX-01）

功能提交 `b86aa8aa04041ba263d8fc98922626d0df4ccf38` 触发 `backend-ci` run **`50243608526`**，**conclusion=success**：

| Job ID | 名称 | 结论 |
| ---: | --- | --- |
| `154961815584` | api-test（Ruff lint、Mypy type check、Pytest no database implementation authorized） | success |
| `154961815578` | worker-test（Ruff lint、Pytest worker real Redis） | success |
| `154961815365` | compose-validate（Validate docker compose） | success |

`frontend-ci` 本次未触发：本次提交仅修改 `apps/api/**`，而 `frontend.yml` 仅在 `apps/web/**`、`pnpm-lock.yaml`、`pnpm-workspace.yaml`、`frontend.yml` 路径变更时触发；前端无代码改动，无需重跑。未出现付款或额度导致的 `CI BLOCKED`。

### 10.7 尚存限制

- InMemory Repository 使试验检测数据仅运行时有效，服务重启即丢失（与既有治理状态一致）。
- 报告复核仍无正式授权流程：未建立真实身份前，报告保持 `pending`，不提供 / 不显示虚假的“复核完成”操作。
- 检测机构资质仅记录用户提供的信息，不自动声称已完成官方核验；检测结果必须由用户录入或来自委托机构，未录入报告不得视为合格。
- 本地未启动真实 Postgres/Redis 服务，3 个环境依赖测试仅在 CI（提供服务）中执行。
- 数据库持久化与正式身份 / 第三方资质核验仍按既有治理状态（GD-06=DEFER、GD-07=HOLD、G0=HOLD、B1/B2/B3=NOT AUTHORIZED、ORM/Alembic=NOT AUTHORIZED、DDL/DML=NOT AUTHORIZED）保留。

### 10.8 FIX-01 提交

| 项目 | 内容 |
| --- | --- |
| 修复前远程 HEAD | `7b6f507b82e23f8b7e9012f5fc78b20ce9c38fac` |
| FIX-01 功能提交（完整 SHA） | `b86aa8aa04041ba263d8fc98922626d0df4ccf38` |
| FIX-01 功能提交信息 | `fix(testing): enforce numbering and report integrity` |
| FIX-01 变更文件 | `apps/api/app/modules/testing.py`、`apps/api/tests/test_testing.py`、`apps/api/tests/test_testing_fix01.py`（3 文件，+623 / −11） |
| 推送 | `7b6f507..b86aa8a  main -> main` |

---

## 11. FIX-01A-R1：强制检测失败结论一致性

### 11.1 问题与修复

FIX-01 后的 `_validate_report_consistency()` 仅在整体结论为 `pass` 时校验参数，导致参数结论已为 `fail` 而整体结论仍可为 `undetermined`，违反业务规则「只要任意一个检测参数为 fail，报告整体结论就必须为 fail」。

修复 `_validate_report_consistency(parameters, conclusion)`（`apps/api/app/modules/testing.py`）：

1. 只要存在任意参数 `conclusion == "fail"`，整体 `conclusion` 必须为 `"fail"`；否则抛 `BusinessRuleError`（HTTP 422）。
2. 存在 fail 参数但整体为 `pass` 或 `undetermined`，均返回 HTTP 422。
3. 整体为 `pass` 时继续执行原有完整性校验（参数非空、每个参数有有效数值、每个参数结论均为 pass）。
4. 保留现有 Decimal 精度与 `ROUND_HALF_UP` 规则。
5. 创建（`create_report`）与 PATCH（`update_report`）共用同一校验方法。
6. PATCH 继续对合并后的完整报告校验，失败时原记录完全不变（先校验后写入，原子拒绝）。
7. 未改变报告复核状态保护、编号唯一性及其他业务行为。

### 11.2 补充测试（新增 5 项，`apps/api/tests/test_testing_fix01.py`）

| 测试 | 结果 |
| --- | --- |
| 参数 fail、整体 undetermined：创建 422 | passed |
| 参数 fail、整体 pass：422（沿用 FIX-01C 既有测试） | passed |
| 参数 fail、整体 fail：创建成功 | passed |
| PATCH 参数改为 fail、整体保持 undetermined：422，原报告完全不变 | passed |
| PATCH 参数改为 fail、同时整体改为 fail：成功 | passed |
| 多参数中任意一项 fail、整体非 fail：拒绝 | passed |

### 11.3 本地验证结果（本次 FIX-01A-R1 实际执行）

| 检查 | 结果 |
| --- | --- |
| 后端专项 `tests/test_testing_fix01.py` | **30 passed**（25 既有 + 5 新增） |
| 后端专项 `tests/test_testing.py`（既有） | **20 passed** |
| 后端全量 pytest（忽略 `tests/test_b1_database.py`） | **589 passed**（本地排除 3 个依赖真实 Postgres/Redis 服务的环境测试） |
| Ruff：`ruff check app tests` | `All checks passed!` |
| Mypy：`mypy app` | `Success: no issues found in 58 source files` |

前端未修改，未重复前端构建与测试（符合本次范围）。

### 11.4 GitHub Actions 真实验证（本次 FIX-01A-R1）

功能提交 `bcf11f60bc64024d6bc9574b57df59d0d5bc239c` 触发 `backend-ci` run **`50245990510`**，**conclusion=success**：

| Job ID | 名称 | 结论 |
| ---: | --- | --- |
| `154969649311` | api-test（Ruff lint、Mypy type check、Pytest no database implementation authorized） | success |
| `154969649104` | worker-test（Ruff lint、Pytest worker real Redis） | success |
| `154969648822` | compose-validate（Validate docker compose） | success |

未出现付款或额度导致的 `CI BLOCKED`。

### 11.5 FIX-01A-R1 提交

| 项目 | 内容 |
| --- | --- |
| 修复前远程 HEAD | `ed5920c0f19b110fe163e32dcff4010f57bd0c99` |
| FIX-01A-R1 功能提交（完整 SHA） | `bcf11f60bc64024d6bc9574b57df59d0d5bc239c` |
| FIX-01A-R1 功能提交信息 | `fix(testing): enforce failed parameter conclusion` |
| FIX-01A-R1 变更文件 | `apps/api/app/modules/testing.py`、`apps/api/tests/test_testing_fix01.py`（2 文件，+129 / −1） |
| 推送 | `ed5920c..bcf11f6  main -> main` |
