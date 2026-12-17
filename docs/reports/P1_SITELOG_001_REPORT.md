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

## 10. FIX-01：施工日志 Repository 并发安全修复（追加记录）

本节为 FIX-01 追加证据，不覆盖第 1–9 节的原始交付记录。

### 10.1 修复基线与提交

| 项目 | 内容 |
| --- | --- |
| 修复前 HEAD | `2f86ab6a2cbe67cc569c84b3567ba0402606679e` |
| 基线核对 | 提交前再次 `git fetch origin --prune`，本地 HEAD 与 `origin/main` 一致，未发现他人推进 |
| 修复提交 SHA | `3261aaa684e8ec556bf3aa72c82873259057eb2f` |
| 修复提交短 SHA | `3261aaa` |
| 修复提交信息 | `fix(site-logs): make in-memory repository concurrency safe` |
| 推送结果 | `2f86ab6..3261aaa  main -> main` 快进更新 |
| 本报告 | 在修复提交后单独追加并提交，不计入修复提交的文件变更统计 |

### 10.2 修改文件及行数

修复提交共 **2 个文件**，**566 行新增、267 行删除**。

| 文件 | 新增 | 删除 | 说明 |
| --- | ---: | ---: | --- |
| `apps/api/app/modules/site_log.py` | 293 | 267 | Repository 实例级 `RLock`、UUID4 ID、锁内读写与深拷贝、状态流转原子化 |
| `apps/api/tests/test_site_log.py` | 273 | 0 | 新增 8 个测试：7 类真实并发场景 + 1 个 UUID4 校验 |

### 10.3 并发锁设计

- `InMemorySiteLogRepository.__init__` 持有实例级 `threading.RLock`；并发安全由 Repository 自身保证，不在 API 路由层加锁。
- `list_logs`、`get_log`、`create_log`、`update_log`、`remove_log`、`statistics`、`add_work_item`、`remove_work_item`、`set_labor_records`、`set_equipment_records`、`set_material_records`、`set_quality_safety`、`set_coordination`、`add_attachment`、`remove_attachment`、`submit_log`、`return_log`、`archive_log` 等读写方法均在锁内完成一致性操作。
- 日志编号生成与日志写入位于同一临界区；不同项目继续使用独立 bucket，编号格式保持 `LOG-NNNN` 不变。
- 状态检查、状态更新、事件追加位于同一临界区；事件只追加不覆盖。重复提交仍返回 409，非法流转仍返回 422，归档日志继续禁止普通编辑，操作人继续标注“未建立身份”。
- 对外返回继续使用 Pydantic 深拷贝，不暴露内部可变对象；方法内部嵌套调用使用 `RLock` 避免自锁死锁。

### 10.4 ID 唯一性实现

新增 `_new_id(prefix: str) -> str`，统一返回 `f"{prefix}-{uuid4()}"`。SiteLog、WorkItem、LaborRecord、EquipmentRecord、MaterialUseRecord、QualitySafetyRecord、CoordinationRecord、SiteLogAttachment、StatusEvent 均改用该机制；原有时间戳加内容哈希生成 ID 的方式已全部移除。专项测试逐项断言所有记录 ID 唯一且 UUID version 为 4。

### 10.5 新增并发测试与结果

新增 **8 个测试**，均使用真实 `InMemorySiteLogRepository`，通过 `ThreadPoolExecutor` 与 `Barrier` 制造真实并发，不使用 `sleep`，并断言最终持久化于 Repository 的实际数据：

1. 同项目并发创建 50 条日志：ID 与日志编号全部唯一，最终数量为 50。
2. 两个不同项目并发创建日志：项目数据隔离，ID 全局唯一。
3. 同一日志并发提交：最终仅 1 个有效提交事件，状态为 submitted，操作人为“未建立身份”。
4. 并发提交与退回：最终状态等于最后事件 `to_status`，事件链无非法状态跳变。
5. 并发更新不同日志：无跨日志覆盖。
6. 并发追加施工内容：全部成功写入条目均保留，ID 与内容集合完整。
7. 并发附件新增：30 个附件 ID 唯一，文件名、storage key 与记录内容完整。
8. 全部九类记录 ID 唯一且为 UUID4。

后端专项 `pytest tests/test_site_log.py`：**33 passed**；JUnit `tests=33, failures=0, errors=0, skipped=0`。

### 10.6 后端全量回归与门禁

| 检查 | 结果 |
| --- | --- |
| 后端专项 pytest：`tests/test_site_log.py` | **33 passed**；JUnit `tests=33, failures=0, errors=0, skipped=0` |
| 后端全量 pytest（忽略 `tests/test_b1_database.py`） | **542 passed**；JUnit `tests=542, failures=0, errors=0, skipped=0` |
| Ruff：`python -m ruff check app tests` | `All checks passed!` |
| Mypy：`python -m mypy app` | `Success: no issues found in 56 source files` |

继续遵守当前 CI 对未授权 B1 数据库测试的排除口径；本次未新增数据库实现，也未改变该排除范围。

### 10.7 前端回归（本次未修改前端业务代码）

| 检查 | 结果 |
| --- | --- |
| 前端全量 Vitest | **25 test files passed，279 tests passed** |
| ESLint：`pnpm lint` | `No ESLint warnings or errors` |
| TypeScript：`pnpm typecheck` | 无错误 |
| Next.js production build | 编译成功；生成 26 个静态页面；`/site-logs` 路由正常 |

前端全量测试中的 `materials` / `quality` 既有 `act(...)` 警告仍为非失败提示。本地一次 TypeScript 与构建并发执行时曾因同一 `.next` 缓存目录竞争出现 `TS6053` / `EPERM`；清理被忽略的构建缓存后顺序执行，TypeScript 与生产构建均通过。该现象属于本地构建缓存竞争，不是本次修复引入的源码错误。

### 10.8 GitHub Actions 真实验证

本次修复提交实际触发并完成了 `backend-ci`；`frontend-ci` 未由该提交触发，状态如实标记为 **NOT TRIGGERED**，不声称 PASS。前端门禁以本地实际执行结果为准。

| Workflow | Run ID | 触发提交 | 结论 | Job 结果 | URL |
| --- | ---: | --- | --- | --- | --- |
| `backend-ci` | `50074748982` | `3261aaa684e8ec556bf3aa72c82873259057eb2f` | **success** | `api-test` success（ID `154379315067`）；`compose-validate` success（ID `154379315605`）；`worker-test` success（ID `154379315660`） | https://github.com/bartluo/construction/actions/runs/50074748982 |
| `frontend-ci` | — | `3261aaa684e8ec556bf3aa72c82873259057eb2f` | **NOT TRIGGERED** | 未启动，无 Job 结果 | — |

`backend-ci` 的 `api-test` 中 Ruff、Mypy、Pytest（未授权数据库实现）均成功；`worker-test` 与 `compose-validate` 均成功。Run 中存在 Node.js 20 被运行时强制升级到 Node.js 24 的既有弃用注释，不影响结论。未出现付款或额度不足导致的 `CI BLOCKED`。

### 10.9 治理边界声明

FIX-01 未改变任何既有治理状态：GD-06=`DEFER`，GD-07=`HOLD`，G0=`HOLD`，B1/B2/B3=`NOT AUTHORIZED`，ORM/Alembic=`NOT AUTHORIZED`，DDL/DML=`NOT AUTHORIZED`。未新增 ORM 模型、Alembic migration 或业务数据库表；未连接业务 PostgreSQL 执行写操作；未将 InMemory Repository 改为数据库 Repository；未修改其他已验收模块的业务规则。

### 10.10 FIX-01 结论

Repository 所有写操作均具备线程安全保护，日志编号与记录 ID 并发唯一，状态流转与事件追加原子一致，8 个新增测试全部通过，后端专项与全量测试、Ruff、Mypy、前端全量门禁及 GitHub Actions 后端 CI 均通过。数据库治理授权边界未变化，FIX-01 完成，等待负责人复核。
