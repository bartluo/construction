# P1-LABOR-001 施工劳务与人员管理模块交付报告

## 1. 基线、提交与最终状态

| 项目 | 值 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 基线 SHA | `ef45ff4396eaccd4bda835686c1b7ed95489e120` |
| 后端功能提交 | `b933730a759149b08744a2cf92acdab8d2968326` |
| 前端功能提交 | `faa2299a4c0e94986e7915574e34a127f2506fe2` |
| 后端测试补齐提交 | `03e342cd261586fdce299dbd6dd1835d556aa26a` |
| 最终功能 HEAD（报告提交前） | `03e342cd261586fdce299dbd6dd1835d556aa26a` |
| 报告提交后 HEAD | 以 `git rev-parse HEAD` 实际输出为准（见交付摘要） |

说明：报告文件本身提交后会产生新的 HEAD；因此报告内记录的是报告提交前的最终功能 HEAD，确保该 SHA 对应全部功能代码与测试。

## 2. 变更清单

基线至最终功能 HEAD 共 16 个文件，10,404 行新增、1 行删除。

### 后端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/labor.py` | 新增 | 领域模型、状态机、Protocol、InMemoryLaborRepository、统计与预警计算 |
| `apps/api/app/api/labor.py` | 新增 | 49 个 HTTP 操作、33 个唯一路径模板，统一响应/异常/分页 |
| `apps/api/app/main.py` | 修改 | 注册 labor repository 与 router，注入 WBS/安全只读关联 |
| `apps/api/tests/test_labor.py` | 新增 | 32 个后端测试用例 |

### 前端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/labor/page.tsx` | 新增 | 页面入口、权限门禁、元数据 |
| `apps/web/src/app/(app)/labor/labor-workspace.tsx` | 新增 | 项目切换、并行加载、错误/重试、14 分区编排 |
| `apps/web/src/app/(app)/labor/types.tsx` | 新增 | 状态/类型标签、空数据、 domain helpers |
| `apps/web/src/app/(app)/labor/ui.tsx` | 新增 | 面板、字段、按钮、脱敏与金额格式化组件 |
| `apps/web/src/app/(app)/labor/labor-overview-sections.tsx` | 新增 | 劳务总览、人员档案与预警分区 |
| `apps/web/src/app/(app)/labor/labor-person-sections.tsx` | 新增 | 人员档案、劳务公司、班组、进退场、证书分区 |
| `apps/web/src/app/(app)/labor/labor-attendance-sections.tsx` | 新增 | 考勤管理、月度考勤、请假管理分区 |
| `apps/web/src/app/(app)/labor/labor-training-wage-sections.tsx` | 新增 | 教育培训、安全交底、工资台账分区 |
| `apps/web/src/lib/api-client.ts` | 修改 | 劳务类型定义与 47 个 API 函数 |
| `apps/web/src/lib/permissions/codes.ts` | 修改 | 6 个劳务权限码与权限组 |
| `apps/web/src/lib/navigation/menu.ts` | 修改 | “劳务与人员管理 / 劳务工作台”菜单 |
| `apps/web/tests/components/labor-workspace.test.tsx` | 新增 | 14 个前端测试用例 |

## 3. 后端业务能力

### 3.1 领域模型与通用机制

- `LaborRepository` Protocol + `InMemoryLaborRepository` 实现。
- `threading.RLock` 保护全部写操作与编号自增；编号格式 `PREFIX-YYYYMMDD-NNNN`。
- 编号前缀：公司 `LCO`、班组 `TEA`、人员 `PRS`、进场 `LEN`、退场 `LEX`、证书 `CER`、考勤 `ATD`、请假 `LEV`、培训 `TRN`、工资 `WAG`。
- 深拷贝返回、只追加事件历史、`exclude_unset` 部分更新、幂等键复用、失败不写入。
- 统一响应 `result()` / `paginate()`；业务异常 422、冲突 409、不存在 404。
- 身份证号前端展示前脱敏（前 6 后 4），手机号前 3 后 4；内部保留完整值供校验。
- 金额统一 `Decimal`，输入输出保留两位字符串；应发=基础+加班+奖金，实发=应发-扣款，且实发≥0。

### 3.2 状态机与规则

| 对象 | 状态/动作规则 |
| --- | --- |
| 人员 | `registered → pending_entry → active → exited`；停用后禁止新增考勤 |
| 进场 | `pending → passed/rejected`；驳回后允许重新申请；未审核通过不得登记考勤 |
| 退场 | `pending → passed/rejected`；通过后人员置 `exited`，清空班组并保留处理历史 |
| 证书 | 核验状态 `unverified/pending/verified/rejected`；临期/过期与未核验可同时预警，互不掩盖 |
| 考勤 | 同人员同日期唯一；不得早于进场日期；退场/停用禁止登记；更正保留 before/after/reason |
| 请假 | `pending → approved/rejected`；未审批请假不能登记对应日期考勤；统计按审批结果计算 |
| 培训 | 全员参加且无明确 `passed=false` 才标记 `completed`，否则 `failed` |
| 工资 | `draft → pending_confirm → confirmed → pending_payment → paid`；`draft/pending_confirm → cancelled`；已确认不可直接 patch，只能更正；已支付不可删除 |

### 3.3 只读跨模块关联

- `WbsLookup` → `task_repository.get(project_id, task_id)`。
- `SafetyTrainingLookup` → `safety_repository.get_training(project_id, training_id)`；兼容安全模块 `topic` 字段。
- 不写入项目/WBS/安全/其它模块存储。

## 4. API 清单

统一前缀：`/api/v1/projects/{project_id}/labor`。

| 分组 | 方法与路径 |
| --- | --- |
| 总览 | `GET /overview`、`GET /statistics`、`GET /warnings` |
| 档案 | `GET /archive/{person_id}` |
| 劳务公司 | `GET/POST /companies`、`GET/PATCH /companies/{company_id}`、`POST /companies/{company_id}/disable` |
| 班组 | `GET/POST /teams`、`GET/PATCH /teams/{team_id}`、`POST /teams/{team_id}/members`、`GET /teams/{team_id}/members`、`POST /teams/{team_id}/transfer-out`、`POST /teams/{team_id}/leader`、`GET /teams/{team_id}/history` |
| 人员 | `GET/POST /persons`、`GET/PATCH /persons/{person_id}`、`POST /persons/{person_id}/disable` |
| 进场 | `GET/POST /entries`、`POST /entries/{entry_id}/accept` |
| 退场 | `GET/POST /exits`、`POST /exits/{exit_id}/accept` |
| 证书 | `GET/POST /certificates`、`GET/PATCH /certificates/{certificate_id}`、`POST /certificates/{certificate_id}/verify` |
| 考勤 | `GET/POST /attendance`、`POST /attendance/{attendance_id}/correct` |
| 请假 | `GET/POST /leaves`、`POST /leaves/{leave_id}/approve` |
| 培训 | `GET/POST /trainings`、`POST /trainings/{training_id}/record` |
| 工资 | `GET/POST /wages`、`PATCH /wages/{wage_id}`、`POST /wages/{wage_id}/correct`、`POST /wages/{wage_id}/{action}`、`DELETE /wages/{wage_id}` |

所有响应包含 `notice`，明确标注 DEMO ONLY、无鉴权、进程内存、脱敏展示、内部核验不代表官方验证。

## 5. 前端 14 分区

| # | 分区 | 主要能力 |
| --- | --- | --- |
| 1 | 劳务总览 | 人数/在场/班组/考勤/证书/工资统计、工种与班组分布、进退场趋势 |
| 2 | 人员档案 | 建档、修改、组合查询、停用、脱敏展示 |
| 3 | 劳务公司 | 公司建档、修改、停用、信用代码校验提示 |
| 4 | 班组管理 | 建组、成员分配、调出、班组长变更、历史 |
| 5 | 人员进场 | 进场登记、审核/驳回、二次确认 |
| 6 | 人员退场 | 退场申请、未结工资/考勤提示、审核/驳回 |
| 7 | 工种与证书 | 证书登记、修改、核验、临期/过期/未核验预警 |
| 8 | 考勤管理 | 考勤登记、重复/time logic 错误展示、更正 |
| 9 | 月度考勤 | 按月汇总表、演示导出提示 |
| 10 | 请假管理 | 请假申请、审批、按月统计 |
| 11 | 教育培训 | 培训计划、参加结果登记、完成统计 |
| 12 | 安全交底 | 仅展示 `type=disclosure` 的培训记录与登记 |
| 13 | 工资台账 | Decimal 金额、月份唯一、提交/确认/申请支付/支付/作废/删除、更正 |
| 14 | 人员档案与预警 | 警告清单、来源记录 ID、可追溯到人员/证书/工资/培训 |

前端行为：项目切换先清空再并行重载；加载/错误/重试状态完整；写操作二次确认与防重复提交；金额千分位两位小数；身份证/手机号不展示原始值。

## 6. 自动化测试

### 6.1 后端专项测试（32 passed）

测试文件：`apps/api/tests/test_labor.py`。

覆盖项：

- 人员 CRUD、查询、脱敏、并发编号唯一、停用与组合筛选
- 劳务公司 CRUD、停用、信用代码格式校验
- 班组创建、成员分配、单一在场班组、调岗历史、班组长历史
- 进场登记/审核/驳回/重新申请、未审核禁止考勤
- 退场申请/审核、退场后禁止考勤、历史保留
- 证书登记/有效期预警/核验/驳回/预警筛选
- 考勤重复、时间逻辑、更正历史
- 请假审批/驳回/统计、未审批请假禁考勤
- 培训计划/参加登记/完成统计/未完成预警
- 工资 Decimal、月份唯一、幂等、草稿作废、已确认不可直接改、已支付不可删、非法状态跳转
- 人员档案聚合、项目隔离、并发写入、失败无部分写入、总览统计、预警可追溯

命令与结果：

```powershell
$env:PATH = "d:\construction\apps\api\.venv\Scripts;$env:PATH"
ruff check app/modules/labor.py app/api/labor.py app/main.py tests/test_labor.py   # All checks passed!
ruff format --check app/modules/labor.py app/api/labor.py app/main.py tests/test_labor.py  # 4 files already formatted
mypy app/modules/labor.py app/api/labor.py                                       # Success: no issues found in 2 source files
pytest tests/test_labor.py -ra --tb=short                                         # 32 passed, 2 warnings
pytest -q --ignore=tests/test_b1_database.py                                      # exit 0
```

全量回归 CI 结果：`307 passed, 1 warning`（`pytest -v --ignore=tests/test_b1_database.py`，未授权数据库实现测试按既定边界忽略）。

### 6.2 前端测试（176 passed / 18 files）

测试文件：`apps/web/tests/components/labor-workspace.test.tsx`（14 个用例）。

覆盖项：

- 14 分区按精确顺序渲染，逐分区切换显示对应面板
- 人员创建、公司创建、班组创建/分配/调出/更换班组长
- 脱敏值展示且不泄露原始身份证号与手机号
- 进退场审核调用与取消确认不调用
- 证书核验、请假审批、培训/安全交底/工资写入调用
- 考勤防重复提交（提交中只调用一次）
- 月度考勤汇总与演示导出提示
- 项目切换清空重载、失败错误提示与重试

命令与结果：

```powershell
$env:PATH = "C:\Users\Administrator\.workbuddy\binaries\node\versions\22.23.4-6;$env:PATH"
npm run typecheck   # exit 0
npm run lint        # exit 0
npm test -- --run   # Test Files 18 passed (18), Tests 176 passed (176)
npm run build       # exit 0（首次因 .next/standalone 陈旧软链 EPERM，删除 .next 后重建成功）
```

## 7. CI 核验

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| backend-ci | `49572260082` | `03e342cd261586fdce299dbd6dd1835d556aa26a` | `worker-test` (`152640682432`) | success |
| backend-ci | `49572260082` | `03e342cd261586fdce299dbd6dd1835d556aa26a` | `api-test` (`152640682980`) | success（307 passed） |
| backend-ci | `49572260082` | `03e342cd261586fdce299dbd6dd1835d556aa26a` | `compose-validate` (`152640683134`) | success |
| frontend-ci | `49570661441` | `faa2299a4c0e94986e7915574e34a127f2506fe2` | `web-check` (`152634997650`) | success（18 files / 176 tests） |

前端 CI 在前端提交上成功；随后仅后端测试补齐提交未触发前端路径工作流，前端代码未变化。

## 8. 数据库治理边界

| 项 | 状态 | 本次执行 |
| --- | --- | --- |
| GD-06 | DEFER | 未实施 |
| GD-07 | HOLD | 未实施 |
| G0 / Design Gate | HOLD | 未实施 |
| B1 / B2 / B3 | NOT AUTHORIZED | 未实施 |
| ORM 模型 / Alembic Migration | NOT AUTHORIZED | 未新增、未修改 |
| DDL / DML | NOT AUTHORIZED | 未执行 |
| `alembic upgrade/downgrade` | NOT AUTHORIZED | 未执行 |
| PostgreSQL 连接 | NOT AUTHORIZED | 未连接；测试仅注入配置，不访问业务库 |
| RLS / 角色变更 | NOT AUTHORIZED | 未执行 |
| 九张业务表读写 | NOT AUTHORIZED | 未触碰 |

本模块仅使用进程内 `InMemoryLaborRepository`，不引入持久化。

## 9. 已知限制

- 无真实鉴权/RBAC/实名制平台对接，仅按演示权限码展示菜单与页面。
- 证书核验为内部登记，不代表官方证书核验结果。
- 考勤为手工登记，不接真实门禁/闸机数据。
- 工资状态流转为业务演示，不触发真实支付。
- 服务重启后内存数据丢失。
- 跨模块关联只读，不写回项目/WBS/安全等模块。
- 前端导出仅提示演示，无文件生成。
- 日志与响应均不包含完整身份证号或手机号；如输入的手机号格式不合法会被拒绝。

## 10. 验收结论

P1-LABOR-001 后端与前端功能代码、专项测试和既有回归均已提交并推送 `main`；最终功能 HEAD 的三个后端 CI Job 与前端 CI Job 均为 success。数据库治理红线保持未越界，模块按只读关联、内存仓储、脱敏与演示边界交付。
