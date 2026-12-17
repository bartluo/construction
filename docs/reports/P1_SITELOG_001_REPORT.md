# P1-SITELOG-001 施工日志与现场日报管理模块交付报告

## 1. 实施基线与提交

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `c6f035c5b88f5fce5de50add8e8d76399c457fcb` |
| 基线核对 | `git fetch origin --prune` 后本地 HEAD 与 `origin/main` 一致 |
| 功能提交（完整 SHA） | `276f7dcbd694212243222a8798d0613e319f5e09` |
| 功能提交短 SHA | `276f7dc` |
| 功能提交信息 | `feat(site-logs): add construction site log management` |
| 功能提交推送后 `origin/main` HEAD | `276f7dcbd694212243222a8798d0613e319f5e09` |
| 报告文件 | `docs/reports/P1_SITELOG_001_REPORT.md`，在功能提交后单独提交 |

推送为 `c6f035c..276f7dc  main -> main` 快进更新；开发前、暂存前、提交前均复核远程 HEAD，没有覆盖、回退或重写任何他人提交。本报告文件不计入功能提交的文件变更统计。

## 2. 文件变更

功能提交共 **11 个文件**，**4811 行新增、0 行删除**。

| 文件 | 变更 | 新增行 |
| --- | --- | ---: |
| `apps/api/app/modules/site_log.py` | 新增：领域模型、DTO、Repository Protocol、InMemory Repository、Service、统计、状态机 | 1065 |
| `apps/api/app/api/site_log.py` | 新增：17 个 FastAPI 路由与统一响应信封 | 189 |
| `apps/api/app/main.py` | 修改：注册路由、装配 Service 与只读 lookup | 25 |
| `apps/api/tests/test_site_log.py` | 新增：后端专项测试 | 779 |
| `apps/web/src/lib/site-log-api.ts` | 新增：前端类型与 API 客户端 | 421 |
| `apps/web/src/app/(app)/site-logs/page.tsx` | 新增：`/site-logs` 页面与权限门禁 | 22 |
| `apps/web/src/app/(app)/site-logs/sections.tsx` | 新增：12 个业务分区组件 | 1587 |
| `apps/web/src/app/(app)/site-logs/site-logs-workspace.tsx` | 新增：工作台状态、项目切换、筛选、加载/错误/重试 | 338 |
| `apps/web/src/lib/navigation/menu.ts` | 修改：新增“现场日志”菜单 | 6 |
| `apps/web/src/lib/permissions/codes.ts` | 修改：新增施工日志权限码 | 8 |
| `apps/web/tests/components/site-logs-workspace.test.tsx` | 新增：前端 Vitest 组件测试 | 371 |

未新增 ORM 模型、Alembic 迁移、业务数据库表、DDL/DML，也未连接业务 PostgreSQL 执行写入。

## 3. 后端 API

路由前缀：`/api/v1/site-logs`。共 **17 个 API**，统一使用 `build_envelope` 返回 `{ data, page?, request_id? }`；`NotFoundError` → 404，`ConflictError` → 409，`BusinessRuleError` / 请求校验错误 → 422。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/{project_id}/logs` | 日志列表，支持日期、状态、关键词筛选与分页 |
| POST | `/{project_id}/logs` | 创建草稿日志 |
| GET | `/{project_id}/logs/{log_id}` | 日志详情 |
| PATCH | `/{project_id}/logs/{log_id}` | 编辑基本信息 |
| POST | `/{project_id}/logs/{log_id}/submit` | 提交 |
| POST | `/{project_id}/logs/{log_id}/return` | 退回 |
| POST | `/{project_id}/logs/{log_id}/archive` | 归档 |
| POST | `/{project_id}/logs/{log_id}/work-items` | 新增施工内容 |
| DELETE | `/{project_id}/logs/{log_id}/work-items/{item_id}` | 删除施工内容 |
| PUT | `/{project_id}/logs/{log_id}/labor-records` | 整表保存人员投入 |
| PUT | `/{project_id}/logs/{log_id}/equipment-records` | 整表保存设备投入 |
| PUT | `/{project_id}/logs/{log_id}/material-records` | 整表保存材料使用 |
| PUT | `/{project_id}/logs/{log_id}/quality-safety` | 保存质量安全情况 |
| PUT | `/{project_id}/logs/{log_id}/coordination` | 保存现场协调事项 |
| POST | `/{project_id}/logs/{log_id}/attachments` | 添加附件元数据 |
| DELETE | `/{project_id}/logs/{log_id}/attachments/{attachment_id}` | 删除附件元数据 |
| GET | `/{project_id}/statistics` | 日志统计分析 |

## 4. 前端 12 个分区

`/site-logs` 使用 `PermissionGate` 与 `PERMISSIONS.SITE_LOG_VIEW` 门禁，提供项目切换、筛选、分页、加载态、空态、错误态、重试及写操作防重复提交。12 个分区全部实现并可导航：

1. 总览
2. 日志列表
3. 新建施工日志
4. 当日施工内容
5. 人员投入
6. 机械设备投入
7. 材料使用记录
8. 质量与安全情况
9. 现场协调事项
10. 附件与现场照片
11. 日志提交与归档
12. 日志统计分析

基本信息展示由后端派生的星期字段。前端只展示并原样提交后端要求的数字字符串，不自行计算正式工程量、金额或费用。附件是元数据记录，文件内容应存放 storage；本模块不提供伪造文件上传结果的逻辑。

## 5. 核心业务闭环

- **创建与编辑**：创建即为 `draft`；草稿可编辑基本信息和各业务分区。施工日期变更后同步重算星期字段。
- **状态流转**：`draft`/`returned` 可提交；`submitted` 可退回、归档；`returned` 可重新提交；`archived` 禁止普通编辑。重复提交返回 409，非法编辑返回 422。
- **事件不可覆盖**：每次状态变化追加 `StatusEvent`，保留历史轨迹。
- **施工内容**：支持新增/删除条目，WBS 关联只读并校验项目归属。
- **投入记录**：人员、设备、材料按日志日整表保存；数量、台班、时长、工期影响统一 `Decimal(str(value))` + `ROUND_HALF_UP` + 两位小数；负数与布尔值拒绝。
- **质量安全与协调**：质量/安全问题关联仅只读校验项目归属；停工、异常、影响时长进入统计口径。
- **附件**：支持附件元数据新增/删除，记录分类、文件名、content type、storage key、大小与备注。
- **统计**：基于真实 InMemory 日志按日期、班组、部位、人员投入、设备投入、材料用量、停工/异常事项聚合；草稿计入总数但不计入已提交/已归档。材料汇总的数量与记录条数均来自实际记录。
- **项目隔离**：每个项目独立 bucket，Repository 方法先校验项目存在；跨项目访问返回 404。

## 6. 验证与质量门禁

### 6.1 后端

| 检查 | 结果 |
| --- | --- |
| 后端专项 pytest：`tests/test_site_log.py` | **25 passed**；JUnit `tests=25, failures=0, errors=0, skipped=0` |
| 后端全量 pytest（忽略 `tests/test_b1_database.py`） | **534 passed**；JUnit `tests=534, failures=0, errors=0` |
| Ruff：`python -m ruff check app tests` | `All checks passed!` |
| Mypy：`python -m mypy app` | `Success: no issues found in 56 source files` |

本地全量测试仅有 FastAPI/Starlette 依赖弃用提示，不影响结论。`tests/test_b1_database.py` 按现有后端 CI 口径继续忽略，因为 B1 数据库实现未授权。

### 6.2 前端

| 检查 | 结果 |
| --- | --- |
| 前端专项 Vitest：`tests/components/site-logs-workspace.test.tsx` | **11 passed** |
| 前端全量 Vitest | **25 test files passed，279 tests passed** |
| ESLint：`pnpm lint` | `No ESLint warnings or errors` |
| TypeScript：`pnpm typecheck` | 无错误 |
| Next.js production build | 编译成功；生成 26 个静态页面；`/site-logs` 路由已生成 |

前端全量测试中存在来自 `materials` / `quality` 既有测试的 React `act(...)` 警告，均非失败，且不属于本模块。本地首次生产构建因既有 `.next/standalone` 缓存目录 `EPERM` 失败；清理被忽略的构建缓存后重新构建成功，CI 全新检出环境的构建也成功。

## 7. GitHub Actions 真实验证

两个 workflow 均由功能提交 `276f7dcbd694212243222a8798d0613e319f5e09` 触发，真实启动并完成；未出现付款或额度不足导致的 `CI BLOCKED`。

| Workflow | Run ID | 结论 | 关键步骤 | URL |
| --- | ---: | --- | --- | --- |
| `backend-ci` | `50071014601` | **success** | Ruff、Mypy、Pytest（未授权数据库实现）、worker-test、compose-validate | https://github.com/bartluo/construction/actions/runs/50071014601 |
| `frontend-ci` | `50071014927` | **success** | ESLint、TypeScript、Vitest、Next.js production build | https://github.com/bartluo/construction/actions/runs/50071014927 |

CI 有 Node.js 20 被运行时强制升级到 Node.js 24 的弃用注释，属于既有 workflow 环境提示，本次运行结论仍为 success。

## 8. 治理边界与限制

### 8.1 数据库治理

- 继续使用 InMemory Repository；日志数据仅运行时有效，服务重启即丢失。
- 未新增 ORM、Alembic migration、业务数据库表、DDL 或 DML。
- 未连接业务 PostgreSQL，未执行写操作，未恢复数据库实施。
- 治理状态保持不变：GD-06=`DEFER`，GD-07=`HOLD`，G0=`HOLD`，B1/B2/B3=`NOT AUTHORIZED`，ORM/Alembic=`NOT AUTHORIZED`，DDL/DML=`NOT AUTHORIZED`。

### 8.2 身份与授权治理

- 系统没有正式身份上下文；操作人固定标注为“未建立身份”，未伪造提交人、审批人、岗位、授权或电子签名。
- “现场负责人记录”是普通文本字段，不代表正式电子签名或监理审批。
- 日志归档只是业务状态，不是法定工程档案审批。
- 页面权限码只用于现有前端门禁，不构成正式授权能力。

### 8.3 业务口径限制

- 材料使用不是出库单，不扣减库存。
- 人员投入不修改劳务考勤。
- 设备投入不修改设备状态或费用。
- 工期影响不修改 WBS 或施工计划。
- WBS、劳务、设备、物料、质量、安全关联只读取并校验项目归属，不修改上游模块。
- 未修改任何已验收模块的业务状态机。

## 9. 结论

P1-SITELOG-001 的后端领域模型、17 个 API、状态流转、统计、前端 `/site-logs` 工作台 12 分区、前后端测试与全部门禁均已完成并通过本地与 GitHub Actions 真实验证。功能提交已快进推送至 `main`；数据库持久化与正式身份/档案审批仍按既有治理状态保留，不作为本次实施范围。
