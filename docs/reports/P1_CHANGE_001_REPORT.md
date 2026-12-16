# P1-CHANGE-001 工程变更与现场签证管理模块交付报告

## 1. 实施基线

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `51a642297b79fcebfd67de14912df33cd68149fb` |
| 基线核对方式 | `git fetch origin` 后比对本地 HEAD 与 `origin/main`，两者一致，工作区干净 |
| 功能提交 | `61d5c0013d0fc7089f2fdd5cd2067c0552b1bc56` |
| 报告提交 | 本次提交（`docs/reports/P1_CHANGE_001_REPORT.md`） |

基线核对时远程无更新，未发生任何提交覆盖。

## 2. 功能提交

`feat(change): 工程变更与现场签证管理模块 (P1-CHANGE-001)`

提交内容：
- 后端领域模型、`ChangeRepository` Protocol、`InMemoryChangeRepository`、API 路由与测试。
- 前端 `/changes` 路由、12 个业务分区、统一 API Client、权限码与菜单入口。
- 修复既有质量模块逾期用例因本地时区（UTC+8）与后端 UTC 口径不一致导致的跨日误判。

## 3. 文件变更

| 文件 | 变更 | 行数 |
| --- | --- | --- |
| `apps/api/app/modules/change.py` | 新增 | +2602 |
| `apps/api/app/api/change.py` | 新增 | +639 |
| `apps/api/tests/test_change.py` | 新增 | +941 |
| `apps/api/app/main.py` | 修改（挂载仓储与路由） | +58 |
| `apps/api/tests/test_quality.py` | 修改（UTC 日期基准） | +8 / -2 |
| `apps/web/src/lib/change-api.ts` | 新增 | +869 |
| `apps/web/src/app/(app)/changes/sections.tsx` | 新增 | +1083 |
| `apps/web/src/app/(app)/changes/resource-section.tsx` | 新增 | +506 |
| `apps/web/src/app/(app)/changes/changes-workspace.tsx` | 新增 | +341 |
| `apps/web/src/app/(app)/changes/types.ts` | 新增 | +144 |
| `apps/web/src/app/(app)/changes/page.tsx` | 新增 | +21 |
| `apps/web/tests/components/changes-workspace.test.tsx` | 新增 | +646 |
| `apps/web/src/lib/permissions/codes.ts` | 修改（`change:*` 权限码） | +36 |
| `apps/web/src/lib/navigation/menu.ts` | 修改（`/changes` 菜单） | +6 |

合计 14 个文件，+7898 / -2 行。未新增 ORM、迁移、DDL、DML。

## 4. API

路由前缀：`/api/v1/projects/{project_id}/changes`，统一使用现有 `result()` / `paginate()` 响应信封与异常映射
（`NotFoundError`→404、`ConflictError`→409、`BusinessRuleError`→422 `BUSINESS_RULE_VIOLATED`、请求校验→422 `VALIDATION_ERROR`）。

### 4.1 变更申请

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `""` | 列表，支持筛选与分页 |
| POST | `""` | 创建变更（项目内编号唯一） |
| POST | `/search` | 条件检索 |
| GET | `/{change_id}` | 详情 |
| GET | `/{change_id}/detail` | 聚合详情（含评估、签证、工程量、费用、进度、实施、事件、资料） |
| PATCH | `/{change_id}` | 编辑（仅草稿与退回状态） |
| DELETE | `/{change_id}` | 删除（已实施/已归档禁止） |

### 4.2 审批状态机

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/{change_id}/submit` | 提交 |
| POST | `/{change_id}/review` | 进入审核 |
| POST | `/{change_id}/approve` | 审批通过（强制校验必要评估） |
| POST | `/{change_id}/reject` | 退回（意见必填） |
| POST | `/{change_id}/withdraw` | 撤回（原因必填） |
| POST | `/{change_id}/archive` | 归档 |

### 4.3 技术评估

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/{change_id}/assessments` | 评估记录列表（只追加） |
| POST | `/{change_id}/assessments` | 追加评估记录 |

### 4.4 现场签证

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/visits` | 签证列表 |
| POST | `/visits/search` | 签证检索 |
| POST | `/visits` | 创建签证（必须关联真实资料） |
| GET | `/visits/{visit_id}` | 详情 |
| PATCH | `/visits/{visit_id}` | 编辑（仅草稿与退回） |
| POST | `/visits/{visit_id}/submit` | 提交 |
| POST | `/visits/{visit_id}/verify` | 现场核实 |
| POST | `/visits/{visit_id}/review` | 费用审核 |
| POST | `/visits/{visit_id}/approve` | 审批通过 |
| POST | `/visits/{visit_id}/reject` | 退回 |
| POST | `/visits/{visit_id}/withdraw` | 撤回 |
| POST | `/visits/{visit_id}/archive` | 归档 |
| GET | `/{change_id}/visits` | 变更关联签证 |

### 4.5 工程量确认

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/quantities` | 工程量列表 |
| POST | `/quantities` | 登记工程量明细 |
| POST | `/quantities/{quantity_id}/verify` | 现场核实数量 |
| POST | `/quantities/{quantity_id}/review` | 审核数量 |
| POST | `/quantities/{quantity_id}/confirm` | 确认数量（须已完成审核） |

### 4.6 费用测算

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/costs` | 费用列表 |
| POST | `/costs` | 创建费用测算（税额、含税金额后端计算） |
| POST | `/costs/{cost_id}/review` | 审核费用 |
| POST | `/costs/{cost_id}/confirm` | 确认费用 |

### 4.7 进度影响与实施跟踪

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/impacts` | 进度影响列表 |
| POST | `/impacts` | 登记进度影响（延误天数后端计算） |
| GET | `/{change_id}/implementation` | 实施记录 |
| POST | `/{change_id}/implementation` | 登记实施（仅审批通过后） |
| PATCH | `/{change_id}/implementation` | 更新实施进度 |
| POST | `/{change_id}/implementation/checks` | 追加现场/质量/安全检查关联 |
| POST | `/{change_id}/implementation/complete` | 实施完成确认（独立于审批状态） |

### 4.8 归档、统计与预警

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/{change_id}/archive-check` | 归档资料完整性检查 |
| GET | `/statistics` | 变更与签证统计 |
| GET | `/warnings` | 预警（超期未处理、缺少附件、已批准未实施） |
| GET | `/events` | 事件历史（只追加） |
| GET | `/cost-links` | 成本待处理关联记录（只读关联，不伪造成本已入账） |

## 5. 前端分区

路由 `/changes`，页面 `apps/web/src/app/(app)/changes/page.tsx`，工作台 `changes-workspace.tsx`。

| # | 分区 | 主要能力 |
| --- | --- | --- |
| 1 | 变更总览 | 聚合统计与状态分布 |
| 2 | 变更申请 | 创建、编辑、筛选、分页、删除 |
| 3 | 技术评估 | 追加评估记录、查看评估清单 |
| 4 | 变更审批 | 提交、审核、通过、退回、撤回、归档 |
| 5 | 现场签证 | 签证创建（必须关联资料）、编辑、筛选 |
| 6 | 现场核实 | 核实意见与核实人员登记 |
| 7 | 工程量确认 | 明细登记、核实、审核、确认 |
| 8 | 费用测算 | 费用登记、审核、确认 |
| 9 | 进度影响 | 日期区间与关键线路登记 |
| 10 | 变更实施 | 实施登记、进度更新、检查关联、完成确认 |
| 11 | 关联资料与归档 | 资料清单、归档检查、事件历史、成本待处理关联 |
| 12 | 统计与预警 | 统计指标与预警清单 |

全部通过统一 API Client（`apps/web/src/lib/change-api.ts`）调用后端。分区统一具备加载、空态、错误、重试、防重复提交、编辑回填与成功后刷新。

## 6. 业务规则

### 6.1 变更状态机

`draft → submitted → reviewing → approved`，分支状态 `rejected`、`withdrawn`、`implemented`、`archived`。

- 仅 `draft`、`rejected` 允许编辑原始申请。
- `reviewing` 状态禁止修改原始申请。
- 退回（`rejected`）后可修改并重新提交。
- 审批通过前不得登记正式实施。
- 未批准变更不计入正式变更金额。
- 已实施变更禁止删除。
- 撤回必须填写原因。
- 每次状态变化记录操作人、时间、意见与前后状态（事件历史只追加）。

### 6.2 现场签证状态机

`draft → submitted → verified → reviewed → approved → archived`，支持退回与撤回分支。

- 签证必须关联资料模块中真实存在的现场事件资料，不接受仅凭描述生成已批准签证。
- 核实、审核动作分别记录意见与人员，且顺序受后端强制。

### 6.3 工程量与金额

- 数量与金额统一使用 `Decimal`，量化方式 `ROUND_HALF_UP`。
- 数量保留 3 位小数，金额保留 2 位小数。
- 禁止负数量。
- 合价由后端按单价乘数量计算后整体量化，前端不可覆盖。
- 修改工程量生成新版本并保留历史。
- 确认数量必须关联已完成的审核动作。
- 重复提交按幂等键去重，不重复累计。

### 6.4 费用与成本影响

- 税额与含税金额由后端计算。
- 未审批变更不计入正式批准变更金额；未确认签证不计入正式确认签证金额。
- 预计费用、审核费用、已确认费用三类分别统计，互斥口径。
- 成本模块只读：仅生成"待处理关联记录"，不修改成本模块 Repository，不伪造成本已入账。

### 6.5 进度与实施

- 进度模块只读；未经正式审批不得自动修改已发布施工计划。
- 预计延误天数由后端依据原/调整后计划日期计算。
- 审批通过不等于实施完成；实施完成须单独登记，并保留实施过程事件。

### 6.6 归档与资料

- 仅引用工程资料模块中真实存在的档案，不复制伪造资料记录。
- 归档前执行完整性检查，缺项不允许归档。
- 已归档变更与签证展示完整资料清单与事件历史。

### 6.7 并发与一致性

- `threading.RLock` 保证并发安全，校验与写入在同一锁内原子完成。
- 失败不产生部分写入；仓储返回深拷贝。
- 项目严格隔离，跨项目访问返回 404。
- 输入模型 `extra="forbid"` 严格拒绝未知字段。

## 7. 跨模块关联边界

只读关联并校验存在性与项目归属：项目、WBS、施工计划、成本、采购、物料、工程质量、施工安全、设备、劳务、分包、工程资料。

- 不修改上述任何模块的 Repository。
- 变更审批不视为合同正式补充协议签署。
- 签证审核不视为法定工程结算确认。

## 8. 测试结果

### 8.1 后端

| 项目 | 结果 |
| --- | --- |
| `tests/test_change.py` | 29 passed |
| 后端全量 `python -m pytest` | 477 passed |
| `ruff check app tests` | All checks passed |
| `mypy app` | Success: no issues found in 50 source files |
| worker `pytest` | 3 passed |

变更测试覆盖：变更 CRUD、编号唯一、项目隔离、技术评估完整性、审批状态机、非法状态转换阻断、退回后重新提交、
撤回原因必填、现场签证全流程、现场核实、工程量 Decimal 计算与精度、工程量历史版本、费用测算与税额计算、
未审批金额不进入正式统计、进度影响日期计算、实施状态独立于审批状态、资料关联项目校验、幂等、并发写入、
失败原子性、统计准确性、事件历史完整性。全部经真实 FastAPI `TestClient` 验证。

### 8.2 前端

| 项目 | 结果 |
| --- | --- |
| `npx tsc --noEmit` | 通过 |
| `npx next lint` | No ESLint warnings or errors |
| `npx vitest run` | 22 files / 253 tests passed |
| `npx next build` | 构建成功，`/changes` 已生成 |
| `changes-workspace.test.tsx` | 17 passed |

前端测试覆盖：12 个分区渲染、项目切换、加载失败与重试、新增变更成功后刷新、防重复提交、编辑回填与非草稿禁用、
审批退回意见校验、撤回原因必填、技术评估记录展示、签证关联资料、现场核实、工程量明细登记、费用测算、
进度影响、实施完成确认、归档检查与事件历史、统计与预警、写操作失败提示。

### 8.3 既有问题修复

`tests/test_quality.py::test_rectification_overdue_marking` 在干净基线 `51a6422` 上同样失败：
用例使用本地时区 `date.today()`，而后端逾期判定按 UTC 自然日进行，UTC+8 环境跨日后 `deadline`
等于 UTC 当日，被判为未逾期。已将该用例日期基准改为 `datetime.now(UTC).date()`，未改动任何业务逻辑。

## 9. CI 运行结果

| 工作流 | Run ID | 提交 | 结果 |
| --- | --- | --- | --- |
| backend-ci | `49845106789` | `61d5c00` | success（api-test、compose-validate、worker-test 全部通过） |
| frontend-ci | `49845106532` | `61d5c00` | success（ESLint、tsc、Vitest、Next.js build 全部通过） |

## 10. 已知限制

- 仓储为 `InMemoryChangeRepository`，进程重启后数据不保留，未接入任何持久化存储。
- 本地 `docker compose config` 依赖仓库根 `.env`，本地未创建该文件；CI 中 `compose-validate` 作业已通过。
- 附件与资料关联以 `document_id` 引用工程资料模块记录，模块自身不做文件存储与版本管理。
- 变更审批结果不代表合同补充协议已签署，签证审核结果不代表法定工程结算已确认，仅作为项目内部管理留痕。
- 成本同步仅生成待处理关联记录，不产生成本模块实际入账。

## 11. 治理状态

| 治理项 | 状态 |
| --- | --- |
| GD-06 | `DEFER` |
| GD-07 | `HOLD` |
| G0 / Design Gate | `HOLD` |
| B1 / B2 / B3 | `NOT AUTHORIZED` |
| ORM / Alembic | `NOT AUTHORIZED` |
| DDL / DML | `NOT AUTHORIZED` |

本阶段未新增 ORM、迁移、DDL、DML，未连接业务 PostgreSQL，未修改现有九张业务表。
