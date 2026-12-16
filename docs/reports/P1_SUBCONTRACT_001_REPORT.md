# P1-SUBCONTRACT-001 分包合同与分包履约管理模块交付报告

## 1. 基线、提交与最终状态

| 项目 | 值 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 基线 SHA | `3478ebcff31254fb9f1798632b9f7bc778314c42` |
| 功能提交 SHA | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` |
| 最终功能 HEAD（报告提交前） | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` |
| 报告提交后 HEAD | 以 `git rev-parse HEAD` 实际输出为准（见交付摘要） |

说明：功能代码与报告分开提交；报告文件提交后会产生新 HEAD，因此报告内记录的是报告提交前的最终功能 HEAD，确保该 SHA 对应全部功能代码与测试。

## 2. 变更清单

基线至最终功能 HEAD 共 12 个文件，9,718 行新增、1 行删除。

### 后端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/subcontract.py` | 新增 | 领域模型、状态机、Protocol、InMemorySubcontractRepository、预警/统计计算 |
| `apps/api/app/api/subcontract.py` | 新增 | 统一前缀 `/api/v1/projects/{project_id}/subcontracts` 的路由与动作 |
| `apps/api/app/main.py` | 修改 | 注册 subcontract repository 与 router，注入 WBS/进度/质量/安全/劳务只读关联 |
| `apps/api/tests/test_subcontract.py` | 新增 | 20 个后端专项测试用例 |

### 前端

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/subcontracts/page.tsx` | 新增 | 页面入口、权限门禁、元数据 |
| `apps/web/src/app/(app)/subcontracts/subcontract-workspace.tsx` | 新增 | 项目切换、并行加载、错误/重试、防重复提交、12 分区编排 |
| `apps/web/src/app/(app)/subcontracts/types.ts` | 新增 | 状态/类型标签、空数据、分区定义、公共 props |
| `apps/web/src/app/(app)/subcontracts/resource-section.tsx` | 新增 | 通用业务分区：表单创建、动作二次确认、表格、加载/空/错误/重试 |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | 新增 | 12 个业务分区组件 |
| `apps/web/src/lib/api-client.ts` | 修改 | 分包类型定义与 47 个 API 函数 |
| `apps/web/src/lib/navigation/menu.ts` | 修改 | “分包管理”菜单项与权限码 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 新增 | 14 个前端专项测试用例 |

## 3. 后端业务能力

### 3.1 领域模型与通用机制

- `SubcontractRepository` Protocol + `InMemorySubcontractRepository` 实现。
- `threading.RLock` 保护全部写操作；项目隔离；项目+操作维度幂等键。
- 事件历史、合同版本/变更历史只追加；返回一律深拷贝（`model_copy(deep=True)`）。
- 校验与写入在同一个锁内原子完成，失败不写入。
- 金额统一 `Decimal`，`ROUND_HALF_UP`：`_money` 两位、`_qty` 三位、`_rate` 四位；对外金额暴露为字符串。
- 税额 = 不含税金额 × 税率；含税 = 不含税 + 税额；测试校验三者关系。

### 3.2 状态机与规则

| 对象 | 状态/动作规则 |
| --- | --- |
| 分包单位 | `active → disabled`；停用后不可新增合同/证书 |
| 证书 | `verifying → verified/rejected`；核验仅登记，不代表官方验证 |
| 合同 | `draft → active → archived`；清单变更/补充协议需合同生效后；归档后不可改 |
| 变更 | `draft → submitted → approved/rejected`；金额影响合同总价 |
| 进场 | `pending → passed/rejected`；同一天退场后再次进场以 `(日期, created_at)` 元组区分 |
| 退场 | `pending → passed/rejected`；通过后履约范围结束 |
| 计量 | `submitted → reviewed → confirmed/corrected`；超合同额/超清单量拒绝 |
| 付款 | `draft → pending_confirm → confirmed → pending_payment → paid`；余额不足拒绝；已确认不可直接改 |
| 履约评价 | `pending → completed → finalized/archived` |

非法状态跳转抛 `BusinessRuleError` → HTTP 422；不存在抛 `NotFoundError` → HTTP 404。

### 3.3 只读跨模块关联

- WBS、进度、质量、安全、劳务关联均为只读，且必须校验 `project_id` 归属。
- 缺失、跨项目、无效关联一律拒绝。
- 模块不伪造上游正式进度/质量/安全闭合，不写入其它模块存储。

## 4. API 清单

统一前缀：`/api/v1/projects/{project_id}/subcontracts`。

| 分组 | 方法与路径 |
| --- | --- |
| 总览 | `GET /overview`、`GET /statistics`、`GET /warnings`、`GET /events` |
| 档案 | `GET /archive/{party_id}` |
| 分包单位 | `GET/POST /parties`、`GET/PATCH /parties/{party_id}`、`POST /parties/{party_id}/disable` |
| 证书 | `GET/POST /certificates`、`GET/PATCH /certificates/{certificate_id}`、`POST /certificates/{certificate_id}/verify` |
| 合同 | `GET/POST /contracts`、`GET/PATCH /contracts/{contract_id}`、`POST /contracts/{contract_id}/activate`、`POST /contracts/{contract_id}/archive` |
| 合同汇总 | `GET /contracts/{contract_id}/totals` |
| 清单 | `GET/POST /contracts/{contract_id}/items`、`GET/PATCH /contracts/{contract_id}/items/{item_id}`、`DELETE /contracts/{contract_id}/items/{item_id}` |
| 变更 | `GET/POST /contracts/{contract_id}/changes`、`POST /changes/{change_id}/review` |
| 进场 | `GET/POST /entries`、`POST /entries/{entry_id}/{action}` |
| 退场 | `GET/POST /exits`、`POST /exits/{exit_id}/{action}` |
| 计量 | `GET/POST /measurements`、`POST /measurements/{measurement_id}/review`、`POST /measurements/{measurement_id}/correct` |
| 付款 | `GET/POST /payments`、`POST /payments/{payment_id}/review`、`POST /payments/{payment_id}/{action}` |
| 关联 | `GET/POST /relations`、`GET/PATCH /relations/{relation_id}`、`GET/POST /issue-links`、`GET/POST /labor-links` |
| 评价 | `GET/POST /evaluations`、`POST /evaluations/{evaluation_id}/{action}` |

所有响应包含 `notice`，明确标注 DEMO ONLY、无鉴权、进程内存、无真实支付、核验不代表官方验证、跨模块关联只读。

## 5. 前端 12 分区

| # | 分区 | 主要能力 |
| --- | --- | --- |
| 1 | 分包总览 | 单位/合同/计量/付款/预警统计、关键指标、最近事件 |
| 2 | 单位档案 | 建档、修改、停用、查询 |
| 3 | 资质证照 | 登记、修改、核验、预警 |
| 4 | 合同管理 | 合同登记、修改、生效、归档、总价汇总 |
| 5 | 清单管理 | 清单项新增、修改、删除、金额校验 |
| 6 | 变更与补充协议 | 变更/补充协议登记、审批、金额影响 |
| 7 | 进退场与履约范围 | 进场/退场登记、审核/驳回、履约范围展示 |
| 8 | 工程量申报 | 申报登记、超合同/超清单量错误展示 |
| 9 | 审核与计量 | 审核/确认、更正（含补充表单） |
| 10 | 付款申请与应付台账 | 付款申请、确认、余额不足提示、支付/作废、台账 |
| 11 | 履约预警与问题关联 | 预警清单、质量/安全/劳务只读关联 |
| 12 | 履约评价与档案 | 履约评价、评价状态动作、档案时间线 |

前端行为：项目切换先清空并重置到总览再并行重载；加载/空/错误/重试状态完整；写操作二次确认与防重复提交；所有写入经 `@/lib/api-client`；金额千分位两位小数。

## 6. 自动化测试

### 6.1 后端专项测试（20 passed）

测试文件：`apps/api/tests/test_subcontract.py`。

覆盖项：

- 分包单位/证书/合同/清单 CRUD 与状态流转、停用与归档
- 金额 Decimal 舍入：税额 = 不含税 × 税率、含税 = 不含税 + 税额
- 合同生效后清单/变更可用、生效/归档动作、归档后不可改
- 变更审批、金额影响、事件/版本/变更历史可追溯
- 进场/退场状态机、同一天退场再进场、审核/驳回
- 计量申报/审核/确认/更正、超合同额/超清单量拒绝
- 付款申请/确认/支付/余额不足、重复提交、幂等键
- 并发写入、项目隔离、失败无部分写入
- 跨模块 WBS/进度/质量/安全/劳务只读关联，缺失/跨项目/无效拒绝
- 预警可追溯、总览统计、查询参数校验、事件历史

命令与结果：

```powershell
$env:PATH = "d:\construction\apps\api\.venv\Scripts;$env:PATH"
ruff check app/modules/subcontract.py app/api/subcontract.py app/main.py tests/test_subcontract.py  # All checks passed!
mypy app/modules/subcontract.py app/api/subcontract.py                                          # Success: no issues found
pytest tests/test_subcontract.py -q                                                              # 20 passed
pytest -q --ignore=tests/test_b1_database.py                                                     # 373 passed
```

### 6.2 前端专项测试（14 passed）

测试文件：`apps/web/tests/components/subcontract-workspace.test.tsx`。

覆盖项：

- 12 分区按精确顺序渲染，逐分区切换显示对应面板
- 单位/证书/合同/清单/变更/进场/退场/计量/付款/评价各分区写入调用
- 停用、核验、生效、删除、批准、审核等动作二次确认调用与取消不调用
- 防重复提交（提交中只调用一次）
- 项目切换清空重载、失败错误提示与重试

命令与结果：

```powershell
$node = "D:\Program Files\Python\Python312\Lib\site-packages\playwright\driver\node.exe"
& $node node_modules/eslint/bin/eslint.js src tests --max-warnings 0  # exit 0
& $node node_modules/typescript/bin/tsc --noEmit                       # exit 0
& $node node_modules/vitest/vitest.mjs run                            # 20 files / 209 tests passed
& $node node_modules/next/dist/bin/next build                          # exit 0，/subcontracts 生成
```

## 7. CI 核验（真实 Job 结果）

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| backend-ci | `49757730856` | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` | `compose-validate` (`153284639569`) | success |
| backend-ci | `49757730856` | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` | `worker-test` (`153284639580`) | success（3 passed） |
| backend-ci | `49757730856` | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` | `api-test` (`153284647765`) | success（373 passed） |
| frontend-ci | `49757730655` | `d59f54ee99eb9ef3eb8eeeb9a43b9546482a12e2` | `web-check` (`153284662100`) | success（20 files / 209 tests） |

说明：以上结果来自 GitHub Actions 真实运行日志，非本地模拟。后端 api-test 为 `373 passed`，frontend web-check 为 `209 passed / 20 files`。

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
| 九张业务表读写 | NOT AUTHORIZED | 未触碰 |

本模块仅使用进程内 `InMemorySubcontractRepository`，不引入持久化。

## 9. 已知限制

- 无真实鉴权/RBAC，仅按演示权限码 `cost:sub_contract:read` 展示菜单与页面。
- 无真实银行支付，付款状态流转为业务演示。
- 证书核验为内部登记，不代表官方证书验证结果。
- 跨模块关联（WBS/进度/质量/安全/劳务）只读，不写回其它模块。
- 服务重启后内存数据丢失。
- 分包单位、合同、计量、付款等为手工登记，不接真实业务系统。
- 前端导出仅提示演示，无文件生成。

## 10. 验收结论

P1-SUBCONTRACT-001 后端与前端功能代码、专项测试和既有回归均已提交并推送 `main`；最终功能 HEAD 的三个后端 CI Job（compose-validate、worker-test、api-test）与前端 CI Job（web-check）均为 success。数据库治理红线保持未越界，模块按内存仓储、只读跨模块关联、Decimal 金额规则与演示边界交付。
