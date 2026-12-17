# P1-SETTLEMENT-001 工程计量、结算与支付申请管理模块交付报告

## 1. 实施基线

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `5baf055bbee5878fd6c0512fdecdca7ce1a89b9e` |
| 基线核对方式 | `git fetch origin --prune` 后比对本地 HEAD 与 `origin/main`，两者一致且工作区干净 |
| 功能提交 | `3845f2f61c22691df2e6add103fa689f5a78362a` |
| 报告提交 | 本次提交（`docs/reports/P1_SETTLEMENT_001_REPORT.md`） |

基线核对时远程无更新；功能提交与推送均为快进，未覆盖任何他人提交，未回退或重写任何已验收模块。

## 2. 功能提交

`feat(settlement): 新增工程计量结算支付管理模块`

提交说明明确声明：金额由后端 Decimal 计算，支付登记仅作内部台账记录。

提交内容：
- 后端：独立 settlement 领域模型、Repository Protocol、`InMemorySettlementRepository`、FastAPI 路由、项目只读 lookup 集成、专项测试。
- 前端：`/settlements` 路由、14 个业务分区、统一 API Client、权限码、菜单入口、组件测试。
- 未新增 ORM、Alembic 迁移、DDL、DML；未连接业务数据库；未执行任何真实支付。

## 3. 文件变更

| 文件 | 变更 | 行数 |
| --- | --- | --- |
| `apps/api/app/modules/settlement.py` | 新增 | +3591 |
| `apps/api/app/api/settlement.py` | 新增 | +742 |
| `apps/api/app/main.py` | 修改（挂载仓储与只读 lookup） | +114 |
| `apps/api/tests/test_settlement.py` | 新增 | +585 |
| `apps/web/src/lib/settlement-api.ts` | 新增 | +710 |
| `apps/web/src/app/(app)/settlements/sections.tsx` | 新增 | +1213 |
| `apps/web/src/app/(app)/settlements/settlements-workspace.tsx` | 新增 | +333 |
| `apps/web/src/app/(app)/settlements/page.tsx` | 新增 | +22 |
| `apps/web/src/lib/permissions/codes.ts` | 修改（`settlement:*` 权限码） | +65 |
| `apps/web/src/lib/navigation/menu.ts` | 修改（`/settlements` 菜单） | +6 |
| `apps/web/tests/components/settlements-workspace.test.tsx` | 新增 | +268 |

合计 11 个文件，+7649 / -0 行。报告文件单独提交，不计入功能提交。

## 4. API

路由前缀：`/api/v1/projects/{project_id}/settlements`，统一使用现有 `result()` / `paginate()` 响应信封与异常映射
（`NotFoundError`→404、`ConflictError`→409、`BusinessRuleError`→422 `BUSINESS_RULE_VIOLATED`、请求校验→422 `VALIDATION_ERROR`）。

静态路由 `/statistics`、`/warnings`、`/events` 在动态路由之前注册，避免被 ID 路径误匹配。`_normalize` 将 Decimal 字段固定序列化为字符串：金额 2 位、工程量 3 位、税率/比例 4 位。

### 4.1 计量清单与计量申报

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/items` | 清单列表，含累计申报/确认量价与剩余量 |
| POST | `/items` | 创建清单项（编码项目内幂等） |
| PATCH | `/items/{item_id}` | 编辑清单项 |
| DELETE | `/items/{item_id}` | 删除清单项 |
| GET | `/measurements` | 计量申报列表 |
| POST | `/measurements` | 创建计量申报，后端计算行金额与合计 |
| PATCH | `/measurements/{measurement_id}` | 编辑草稿申报 |
| DELETE | `/measurements/{measurement_id}` | 删除草稿申报 |

### 4.2 计量状态机与工程量确认

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/measurements/{id}/submit` | 提交申报 |
| POST | `/measurements/{id}/verify-start` | 进入现场核实 |
| POST | `/measurements/{id}/verify` | 登记现场核实数据（只登记，不改变状态） |
| POST | `/measurements/{id}/review` | 复核推进至 `reviewed` |
| POST | `/measurements/{id}/confirm` | 确认工程量并重算清单累计确认量价 |
| POST | `/measurements/{id}/reject` | 退回（意见必填） |
| POST | `/measurements/{id}/withdraw` | 撤回（原因必填） |

### 4.3 结算申请与审核

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/settlements` | 结算申请列表 |
| POST | `/settlements` | 创建结算申请，仅引用已批准变更/已确认签证 |
| PATCH | `/settlements/{settlement_id}` | 编辑草稿 |
| DELETE | `/settlements/{settlement_id}` | 删除草稿 |
| POST | `/settlements/{id}/submit` | 提交 |
| POST | `/settlements/{id}/review` | 审核；`stage=approve` 时实际写入预付款扣回与质保金扣留余额 |
| POST | `/settlements/{id}/reject` | 退回 |
| POST | `/settlements/{id}/withdraw` | 撤回 |

### 4.4 预付款、质量保证金与返还

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/advances` | 预付款列表与余额 |
| POST | `/advances` | 登记预付款 |
| PATCH | `/advances/{advance_id}` | 更新预付款 |
| GET | `/retentions` | 质保金政策列表 |
| POST | `/retentions` | 创建质保金政策 |
| PATCH | `/retentions/{policy_id}` | 更新质保金政策 |
| GET | `/retentions/{policy_id}/releases` | 返还申请列表 |
| POST | `/retentions/{policy_id}/releases` | 创建返还申请 |
| POST | `/releases/{release_id}/submit` | 提交返还申请 |
| POST | `/releases/{release_id}/review` | 审核返还申请 |
| POST | `/releases/{release_id}/reject` | 退回返还申请 |
| POST | `/releases/{release_id}/release` | 释放质保金余额 |

### 4.5 发票、支付申请与支付登记

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/invoices` | 发票登记列表 |
| POST | `/invoices` | 登记发票 |
| DELETE | `/invoices/{invoice_id}` | 删除发票（已核验禁止删除） |
| POST | `/invoices/{invoice_id}/verify` | 登记内部核验状态 |
| GET | `/payments` | 支付申请列表 |
| POST | `/payments` | 创建支付申请 |
| PATCH | `/payments/{payment_id}` | 编辑草稿 |
| DELETE | `/payments/{payment_id}` | 删除草稿 |
| POST | `/payments/{id}/submit` | 提交 |
| POST | `/payments/{id}/review` | 复核 |
| POST | `/payments/{id}/start` | 进入待登记状态 |
| POST | `/payments/{id}/paid` | 人工登记已支付（须凭证或不少于 10 字说明） |
| POST | `/payments/{id}/reject` | 退回 |
| POST | `/payments/{id}/withdraw` | 撤回 |

### 4.6 统计、预警与事件

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/statistics` | 合同/申报/确认/批准/支付/预付款/质保金/发票统计 |
| GET | `/warnings` | 超期未处理、重复支付申请、超合同量、发票差异等预警 |
| GET | `/events` | 状态事件历史（只追加） |

## 5. 前端分区

路由 `/settlements`，页面 `apps/web/src/app/(app)/settlements/page.tsx`，工作台 `settlements-workspace.tsx`。

| # | 分区 | 主要能力 |
| --- | --- | --- |
| 1 | 结算总览 | 合同额、申报/确认/批准/支付、预付款与质保金余额、发票差额 |
| 2 | 计量清单 | 清单 CRUD、累计量价、超合同标记 |
| 3 | 计量申报 | 期次申报、清单行录入、合计展示 |
| 4 | 现场核实 | 核实人员、日期、位置、意见登记 |
| 5 | 工程量确认 | 核实、复核、确认、退回、撤回 |
| 6 | 结算申请 | 结算期创建、来源引用、扣款与税额展示 |
| 7 | 结算审核 | 审核、批准、退回、撤回 |
| 8 | 预付款管理 | 预付款登记、扣回比例与余额 |
| 9 | 质量保证金 | 质保金政策、扣留上限与余额 |
| 10 | 保证金返还 | 返还申请、审核、释放 |
| 11 | 发票登记 | 发票录入、内部核验状态、已核验删除限制 |
| 12 | 支付申请 | 支付申请创建与状态流转 |
| 13 | 支付登记 | 人工登记已支付、凭证/说明校验、风险提示 |
| 14 | 统计与预警 | 统计指标、预警清单、事件历史 |

全部通过统一 API Client `apps/web/src/lib/settlement-api.ts` 调用后端。分区统一具备加载、空态、错误、重试、防重复提交、编辑回填与成功后刷新。金额与工程量直接展示后端返回的字符串，前端不做任何计算。发票登记与支付登记分区展示明确风险提示。

## 6. 业务规则

### 6.1 状态机

- 计量申报：`draft → submitted → verifying → reviewed → confirmed`，分支 `rejected`、`withdrawn`。
- 结算申请：`draft → submitted → reviewing → reviewed → approved`，分支 `rejected`、`withdrawn`。
- 支付申请：`draft → submitted → reviewed → approved → payment_pending → paid`，分支 `rejected`、`withdrawn`。
- 质保金返还：`draft → submitted → approved → released`，分支 `rejected`。
- 仅草稿可编辑原始申请；提交后只能通过状态机动作推进。
- 现场核实只登记数据，不改变状态；复核推进到 `reviewed`；确认才回写清单累计确认量价。
- 所有状态变化记录操作人、意见、原因、前后状态，事件历史只追加。

### 6.2 金额与工程量

- 金额与工程量一律使用 `Decimal`，禁止 float；量化方式 `ROUND_HALF_UP`。
- 金额保留 2 位、工程量保留 3 位、税率/比例保留 4 位。
- 清单金额 = 工程量 × 合同单价（先乘后舍入）；税额 = 不含税金额 × 税率。
- 本期申请净额 = 本期完成产值 − 预付款扣回 − 质保金扣留 − 其他扣款 + 税额。
- 所有金额由后端计算，前端提交的计算值不被采信。

### 6.3 预付款与质保金

- 创建/更新结算时校验预付款与质保金余额足够，但不立即写入。
- 只有 `review_settlement(stage="approve")` 时才实际扣减余额，避免草稿反复修改造成余额污染。
- 质保金释放必须沿 `draft → submitted → approved → released` 推进，释放时扣减余额。

### 6.4 支付与发票边界

- 批准结算不等于已支付；支付申请必须单独提交、复核、批准并进入待登记状态。
- `paid` 仅允许人工登记，且必须提供凭证或不少于 10 字的说明。
- 模块不连接银行、不执行转账、不生成回单；支付登记只是内部台账记录。
- 发票核验状态只是系统内部登记，不代表税务认证；已核验发票禁止删除。

### 6.5 跨模块边界

- 项目、成本合同、分包合同与清单、工程变更、现场签证、工程资料、WBS 与施工进度只通过只读 lookup 读取展示字段。
- 不修改任何上游模块 Repository，不伪造上游记录。
- 未批准变更、未确认签证不得作为正式结算依据。
- 项目严格隔离，跨项目访问返回 404。

### 6.6 并发与一致性

- `threading.RLock` 保证并发安全，校验与写入在同一锁内原子完成。
- 仓储返回深拷贝，避免调用方绕过状态机修改内部对象。
- 输入模型 `extra="forbid"` 严格拒绝未知字段。
- 编号生成、幂等校验、余额校验失败时不留下任何部分数据。

## 7. 测试结果

### 7.1 后端

| 项目 | 结果 |
| --- | --- |
| `tests/test_settlement.py` | 8 passed |
| 本地后端测试（排除需外部服务的健康检查/基础设施/B1 用例） | 通过 |
| `ruff check app tests` | All checks passed |
| `mypy app` | Success: no issues found |
| `python -m py_compile` 对新增核心文件 | 通过 |

专项测试覆盖：计量状态机、Decimal 四舍五入、越级/重复确认拦截、结算计算与重复期号冲突、未确认签证不得作为正式依据、批准结算写入预付款扣回与质保金扣留余额、发票内部核验与已核验删除限制、支付申请/批准/待登记/人工 paid 登记与凭证限制、统计/事件/项目隔离、幂等创建清单项。全部经真实 FastAPI `TestClient` 验证。

### 7.2 前端

| 项目 | 结果 |
| --- | --- |
| `npm run typecheck` | 通过 |
| `npm run lint` | No ESLint warnings or errors |
| `npm test -- --run` | 22 files / 258 tests passed |
| `tests/components/settlements-workspace.test.tsx` | 5 passed |
| `npm run build` | 构建成功，`/settlements` 已生成 |

组件测试覆盖：14 个分区渲染、默认总览、项目切换加载、新增清单项调用后端并刷新、加载失败与重试、发票与支付风险提示。

### 7.3 本地环境说明

本地未启动 PostgreSQL/Redis 容器，因此 `test_health.py`、`test_infra_connections.py`、`test_b1_database.py` 在本地不可完整执行；该类外部服务依赖用例由 CI 的 service containers 覆盖并全部通过。此前清理了陈旧的 `apps/web/.next/standalone` 构建缓存后重新执行 `npm run build` 成功，该目录为构建产物，未纳入提交。

## 8. CI 运行结果

| 工作流 | Run ID | 提交 | 结果 |
| --- | --- | --- | --- |
| frontend-ci | `50001506496` | `3845f2f` | success（ESLint、tsc、Vitest、Next.js build 全部通过） |
| backend-ci | `50001506469` | `3845f2f` | success（api-test、compose-validate、worker-test 全部通过） |

CI 仅有 Node.js 20 actions 弃用提示，不影响作业结论。

## 9. 已知限制

- 仓储为 `InMemorySettlementRepository`，进程重启后数据不保留，未接入任何持久化存储。
- 未授权数据库正式实施，未新增 ORM、Alembic 迁移、DDL、DML，未连接业务 PostgreSQL，未修改既有业务表。
- 不连接银行、不执行真实付款、不生成银行回单；`paid` 只是内部台账状态。
- 发票核验状态只是内部登记，不代表税务认证结果。
- 跨模块只读取展示字段，不产生成本、变更、签证、分包或进度模块的实际入账/审批副作用。
- 附件以 `document_id` 引用工程资料模块记录，模块自身不做文件存储与版本管理。

## 10. 治理状态

| 治理项 | 状态 |
| --- | --- |
| GD-06 | `DEFER` |
| GD-07 | `HOLD` |
| G0 / Design Gate | `HOLD` |
| B1 / B2 / B3 | `NOT AUTHORIZED` |
| ORM / Alembic | `NOT AUTHORIZED` |
| DDL / DML | `NOT AUTHORIZED` |
| 生产数据 / 真实付款 | `NOT AUTHORIZED` |

本阶段严格保持上述治理边界，未越权实施数据库、生产数据或真实支付能力。

## 11. FIX-01：计量核实与工程量确认流程缺口修复

### 11.1 缺陷原因

原实现存在三处互相放大的缺口：

- `InMemorySettlementRepository.verify_measurement()` 对未提交的计量行回退使用申报数量和申报金额，导致遗漏行被当作已核实。
- `review_measurement()` 只检查状态机流转，不检查是否存在完整有效的 `VerificationRecord`，因此现场核实未完成仍可进入复核。
- `confirm_measurement()` 在核实记录缺失时回退到申报数量，且缺少完整核实记录复用校核，可能把未核实数量确认为工程量。

### 11.2 修改内容

修复提交：`7f826387a024a7ffd73585b48055e186f9540107`

- `apps/api/app/modules/settlement.py`
  - 新增 `_require_complete_verification()`：统一校验核实记录存在、覆盖全部计量行、无重复行、无未知行、数量非负、金额按合同单价重新计算、合计一致；校验过程不修改实体。
  - `verify_measurement()` 要求在写入前显式收到全部计量行的核实数量，禁止缺失、重复、未知行和负数；校验全部通过后才写入计量行、核实记录和事件。
  - `review_measurement()` 在状态流转前要求完整有效的现场核实记录。
  - `confirm_measurement()` 在状态流转后要求完整有效的现场核实记录，确认数量取自核实记录，确认金额由核实数量乘合同单价在后端计算；重复确认仍由状态机拒绝，不重复累计。
- `apps/api/tests/test_settlement.py`
  - 新增 16 项真实 FastAPI `TestClient` 测试，覆盖无记录复核、无记录确认、遗漏行、重复行、未知行、零数量明确登记、负数核实数量、完整流程、核实数量与确认数量一致、失败无副作用、重复确认、复核/确认阶段重新校核覆盖性与重复/未知记录行、金额 `ROUND_HALF_UP`。

正常流程保持 `draft → submitted → verifying → reviewed → confirmed`；驳回、撤回等既有状态流转未改变。

### 11.3 本地验证证据（当前验收依据）

在 GitHub Actions 不可用的前提下，本节本地验证结果作为当前阶段的验收证据；未启动的 CI Job 不视为通过，CI 阻塞状态见 11.4。

- 结算专项：`python -m pytest apps/api/tests/test_settlement.py -q`，24 passed（原 8 项 + 新增 16 项）。
- 后端全量（排除本地未启动的 PostgreSQL/Redis 依赖用例）：`484 passed`（JUnit XML 统计 `tests=484 failures=0 errors=0 skipped=0`）。
- 本地执行完整命令时，`test_health.py::test_readiness_checks_real_dependencies`、`test_infra_connections.py` 两项因本机未启动测试用 PostgreSQL/Redis 服务失败；该失败与本次代码修复无关，未连接业务 PostgreSQL。
- `ruff check app tests`：`All checks passed!`
- `mypy app`：`Success: no issues found in 52 source files`
- 前端文件未修改，未重新运行前端 CI；本次修复不需要前端回归。

### 11.4 CI 结果（阻塞）

- GitHub Actions 当前不可用，不能作为本次 FIX-01 的验收依据；当前验收以 11.3 的本地测试、Ruff、Mypy 结果为准。
- backend-ci Run ID：`50008242018`（提交 `7f826387a024a7ffd73585b48055e186f9540107`）；用户确认计费处理后再次重跑，attempt 3 仍为 failure。
- 首次运行及两次失败重跑均被 GitHub Actions 账户侧阻止，作业未实际启动；标注为 `The job was not started because recent account payments have failed or your spending limit needs to be increased`。
- attempt 3 中 `api-test`（Job ID `154153395007`）、`worker-test`（Job ID `154153395405`）、`compose-validate`（Job ID `154153395418`）均为 failure，且失败原因是 Job 未启动，不是测试或校验失败，不能虚报为成功。
- 后续 GitHub Actions 恢复可用后，需要重新运行该 workflow 才能取得可验收的 Backend CI Job 结果；在此之前不将 Backend CI 标记为成功。

### 11.5 治理边界确认

GD-06、GD-07、G0 / Design Gate、B1 / B2 / B3、ORM / Alembic、DDL / DML、生产数据与真实支付授权状态均未改变；本次继续使用 `InMemorySettlementRepository`，未新增数据库持久化代码、未连接业务 PostgreSQL、未执行支付或银行操作。
