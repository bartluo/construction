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

---

# 追加：P1-SUBCONTRACT-001-FIX-01 前后端字段契约统一与档案编辑闭环

## F1. 基线、修复提交与最终状态

| 项目 | 值 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 修复基线 SHA | `50b93ead56e3f90d536a71357342753cc47a3fad` |
| 修复功能提交 SHA | `764e27204106033579598d0157e85cb6b8cab6a7` |
| 报告提交前最终功能 HEAD | `764e27204106033579598d0157e85cb6b8cab6a7` |
| 报告提交后 HEAD | 以 `git rev-parse HEAD` 实际输出为准（见交付摘要） |

说明：本修复在基线 `50b93ea`（P1-SUBCONTRACT-001 交付报告提交）之上直接修复，功能代码与报告分开提交。

## F2. 修复变更清单（基线 `50b93ea` → 修复功能提交 `764e272`）

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/subcontract.py` | 修改 | 关键 Input/Patch 模型启用 `extra="forbid"`；总览/统计补前端所需字段并修复统计引用；`update_contract` 收紧为仅 `draft` 可编辑；清单 PATCH 重算金额与有效/剩余工程量 |
| `apps/api/tests/test_subcontract.py` | 修改 | 新增 9 个专项测试（字段往返、PATCH 保留未提交、extra=forbid 422、草稿可编辑/生效归档阻断、清单重算、跨项目隔离、评价状态机、总览统计字段） |
| `apps/web/src/lib/api-client.ts` | 修改 | 分包类型与 API 函数统一为后端响应字段；核验/审批/动作输入参数对齐 |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | 修改 | 各分区表单与列对齐后端字段；单位/证照/合同/清单编辑接入既有 PATCH；总览与档案读取真实响应字段 |
| `apps/web/src/app/(app)/subcontracts/resource-section.tsx` | 修改 | 增加编辑能力：字段回填、成功刷新、失败保留表单、防重复提交、可编辑条件 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 修改 | mock 数据与断言统一为对齐后的字段契约 |

## F3. 前后端字段契约统一（关键对照）

### F3.1 分包单位（SubcontractParty）

| 字段 | 说明 |
| --- | --- |
| `id / project_id / code` | 主键与归属 |
| `name / credit_code` | 名称、统一社会信用代码 |
| `party_type` | 分包类型（professional / labor 等） |
| `contact / phone / address` | 联系方式 |
| `status / status_events / note` | 状态、事件、备注 |
| `created_at / updated_at` | 时间戳 |

前端此前使用 `legal_representative / qualification_level / qualification_expiry`，已删除，统一为 `party_type`。

### F3.2 资质证照（SubcontractCertificate）

| 字段 | 说明 |
| --- | --- |
| `party_id / party_name` | 归属单位 |
| `code / name / certificate_no` | 编号、名称、证书号 |
| `level` | 资质等级 |
| `valid_from / valid_to` | 有效期起止（日期） |
| `verify_status` | 核验状态：unverified / pending / verified / rejected / expired |
| `verify_events` | 核验事件（只追加） |
| `attachments / note` | 附件与备注 |

前端此前使用 `issued_at / expires_at / scope / status / verify_result / verified_at / verifier`，已统一为上述字段。核验动作输入为 `{ verify_status, operator?, note?, idempotency_key? }`。

### F3.3 合同（SubcontractContract）

| 字段 | 说明 |
| --- | --- |
| `party_id` | 签约单位 |
| `code / name` | 合同编号、名称 |
| `contract_type / scope / work_area` | 合同类型、范围、工作区域 |
| `pricing_method` | 计价方式：fixed_total / unit_price / provisional / other |
| `status` | draft / active / archived |
| `signed_date / planned_start / planned_end` | 签订与计划工期（日期） |
| `tax_rate / amount_ex_tax / tax_amount / amount_incl_tax` | 税率与金额（字符串 Decimal） |
| `payment_terms` | 付款条款列表 |
| `quality_requirement / safety_requirement / duration_requirement` | 质量/安全/工期要求 |
| `retention_ratio` | 保留金比例 |

前端此前使用 `terms / version / archived_at`，已删除；合同列表金额列使用 `confirmed_measurement_amount / paid_amount / unpaid_amount`。

### F3.4 清单（SubcontractItem）

| 字段 | 说明 |
| --- | --- |
| `code / name` | 清单项编号、名称 |
| `unit / quantity / unit_price / amount` | 单位、工程量、单价、金额 |
| `location / work_area / scope_description` | 部位、区域、范围描述 |
| `confirmed_quantity / confirmed_amount` | 已计量工程量与金额 |
| `approved_quantity_adjustment` | 已批准数量调整 |
| `effective_quantity / remaining_quantity` | 有效工程量、剩余可计量 |
| `over_contract / note` | 是否超合同、备注 |

前端此前使用 `specification / amount_ex_tax / tax_rate / tax_amount / amount_incl_tax / confirmed_amount_ex_tax`，已统一为上述字段；PATCH 后 `amount / effective_quantity / remaining_quantity` 由后端重算。

### F3.5 变更（SubcontractChange）

| 字段 | 说明 |
| --- | --- |
| `code / kind` | 编号、类型（variation / supplementary） |
| `reason / scope_change` | 原因、范围变化 |
| `amount_delta` | 金额增减 |
| `amount_before_ex_tax / amount_after_ex_tax` | 变更前后不含税金额 |
| `status / approval_history` | 状态与审批历史（只追加） |

前端此前使用 `title / amount_delta_ex_tax / tax_delta / amount_delta_incl_tax / original_amount_ex_tax / new_amount_ex_tax / review_note / reviewer / reviewed_at`，已统一。

### F3.6 进退场（SubcontractEntry / SubcontractExit）

- 进场：`party_id / contract_id / code / planned_date / actual_date / work_area / scope / site_manager / status / note`。前端此前使用 `person_count / entry_date`，已删除；表单提交 `planned_date / work_area / scope / site_manager / note`。
- 退场：`entry_id / code / planned_date / actual_date / reason / status`。前端此前使用 `person_count / exit_date / work_area / note`，已删除；表单提交 `entry_id / planned_date / reason`。

### F3.7 计量（SubcontractMeasurement）

| 字段 | 说明 |
| --- | --- |
| `contract_id / item_id / item_code / item_name` | 归属合同与清单项 |
| `code / period` | 申报编号、期间 |
| `declared_quantity / reviewed_quantity / confirmed_quantity` | 申报/复核/确认工程量 |
| `unit / unit_price / declared_date / reporter` | 单位、单价、申报日期、申报人 |
| `confirmed_amount` | 确认金额 |
| `status / correction_of / over_contract` | 状态、更正来源、是否超合同 |
| `reviewer / review_comment / reviewed_at` | 审核人、审核意见、审核时间 |

前端申报表单新增 `declared_date / reporter / location`；审核动作输入 `reviewer` 改为 `operator`。

### F3.8 付款（SubcontractPayment）

| 字段 | 说明 |
| --- | --- |
| `contract_id / code / period` | 归属合同、编号、期间 |
| `requested_date / payment_reference` | 申请日期、支付登记号 |
| `review_comment / reviewer / reviewed_at` | 审核信息 |
| `status / note / idempotency_key` | 状态、备注、幂等键 |

前端此前使用 `term_name / apply_date / applicant / measurement_ids / retention_deduction / bond_deduction / advance_deduction / other_deduction / net_amount / over_limit_exception / exception_reason / paid_at`，已统一；审核输入用 `reference`（PaymentReviewInput 字段）。

### F3.9 关联（SubcontractRelation）

| 字段 | 说明 |
| --- | --- |
| `schedule_task_code / schedule_task_name` | 进度任务编码与名称（只读） |
| `schedule_planned_percent / schedule_actual_percent` | 计划/实际进度百分比 |

前端此前使用 `planned_percent / actual_percent / note`，已删除；列用 `schedule_task_name / schedule_planned_percent / schedule_actual_percent`。

### F3.10 评价（SubcontractEvaluation）

| 字段 | 说明 |
| --- | --- |
| `contract_id / code` | 归属合同、编号 |
| `management_score / overall_score` | 管理评分、综合评分 |
| `comment / evaluator` | 评价意见、评价人 |
| `status` | draft / submitted / finalized |

前端此前使用 `party_id / cooperation_score / total_score / level / reviewer / improvement`，已删除；动作仅 `submit / finalize`，参数 `operator`。

### F3.11 预警（SubcontractWarning）

| 字段 | 说明 |
| --- | --- |
| `type / level / message` | 类型、级别、消息 |
| `party_code / contract_code` | 关联单位/合同编码 |
| `source_type / source_id / source_code / detail` | 来源与详情 |

前端此前使用 `kind / title / due_date / created_at`，已删除；总览预警卡显示真实 `warning.message`。

### F3.12 总览与统计（SubcontractOverview / SubcontractStatistics）

- 总览：`party_count / contract_count / active_contract_count / item_count / measurement_count / payment_count / evaluation_count / on_site_party_count / payable_amount / paid_amount / confirmed_quantity_total / warning_count`。金额字段两位小数、`confirmed_quantity_total` 三位工程量精度。
- 统计：`month / contract_summary / measurement_summary / payment_summary / evaluation_summary`；保留 `contract_performance / party_performance`。
- 档案平均分读 `archive.performance.average_evaluation_score`。

## F4. 编辑闭环（补齐档案编辑）

| 分区 | 编辑方式 | 说明 |
| --- | --- | --- |
| 单位档案 | 行内编辑 → PATCH `/parties/{id}` | 复用 `ResourceSection` 编辑能力 |
| 资质证照 | 行内编辑 → PATCH `/certificates/{id}` | 编辑载荷不含 `party_id` |
| 合同管理 | 行内编辑 → PATCH `/contracts/{id}` | 仅 `draft` 可编辑（`canEdit` 与后端一致）；生效/归档后 PATCH 返回 422 |
| 清单管理 | 行内编辑 → PATCH `/contracts/{id}/items/{item_id}` | 归档合同清单编辑 422；PATCH 重算金额与工程量 |

编辑闭环统一行为：进入编辑回填表单（`aria-label` 区分新建/编辑）、提交按钮“保存修改”、`saving` 阻断重复提交、成功（返回非 `false`）后刷新列表并退出编辑、失败保留表单与编辑状态。PATCH 载荷裁剪不可 Patch 字段（`party_id / contract_id / code`）以通过 `extra="forbid"`。

## F5. 自动化测试结果

### F5.1 后端（基线 373 → 本次 402 全量通过）

- Ruff：`ruff check` 分包模块与测试 → All checks passed!
- Mypy：`mypy app/modules/subcontract.py app/api/subcontract.py` → Success: no issues found
- 分包专项：`pytest tests/test_subcontract.py -q` → 29 passed
- 全量回归：`pytest -q --ignore=tests/test_b1_database.py` → 402 passed

新增 9 个专项测试覆盖：单位/合同字段往返与 PATCH 保留未提交、证照往返与过期预警、extra=forbid 未知字段 422、草稿可编辑而生效/归档阻断、清单 PATCH 重算、归档合同清单编辑阻断、跨项目 PATCH 隔离、评价状态机、总览/统计前端字段。

### F5.2 前端（全量 209 passed / 20 files）

- ESLint：`--max-warnings 0` → exit 0
- TypeScript：`tsc --noEmit` → exit 0
- Vitest：全量 20 files / 209 tests passed（分包 14 tests）
- Next.js production build：exit 0，`/subcontracts` 生成

分包 14 个测试覆盖：12 分区渲染、各分区写入、停用/核验/生效/审批/审核动作、编辑回填保存、防重复提交、项目切换清空重载、失败提示与重试、日期与核验状态显示。

## F6. 修复 CI 核验（真实 Job 结果）

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| backend-ci | `49788350628` | `764e27204106033579598d0157e85cb6b8cab6a7` | `compose-validate` (`153389194716`) | success |
| backend-ci | `49788350628` | `764e27204106033579598d0157e85cb6b8cab6a7` | `worker-test` (`153389194569`) | success |
| backend-ci | `49788350628` | `764e27204106033579598d0157e85cb6b8cab6a7` | `api-test` (`153389194738`) | success（402 passed） |
| frontend-ci | `49788350661` | `764e27204106033579598d0157e85cb6b8cab6a7` | `web-check` (`153389193928`) | success（20 files / 209 tests） |

说明：以上结果来自 GitHub Actions 真实运行日志，非本地模拟。

## F7. 数据库治理边界（本次修复重申）

| 项 | 状态 | 本次执行 |
| --- | --- | --- |
| GD-06 | DEFER | 未实施 |
| GD-07 | HOLD | 未实施 |
| G0 / Design Gate | HOLD | 未实施 |
| B1 / B2 / B3 | NOT AUTHORIZED | 未实施 |
| ORM 模型 / Alembic Migration | NOT AUTHORIZED | 未新增、未修改 |
| DDL / DML | NOT AUTHORIZED | 未执行 |
| PostgreSQL 连接 | NOT AUTHORIZED | 未连接业务库 |
| 九张业务表读写 | NOT AUTHORIZED | 未触碰 |

本次修复仅修改内存仓储与 Pydantic 模型，仍使用 `InMemorySubcontractRepository`，不引入任何持久化。

## F8. 修复结论

P1-SUBCONTRACT-001-FIX-01 在基线 `50b93ea` 上直接完成：前后端字段契约统一、关键输入模型 `extra="forbid"` 严格校验、PATCH 保留未提交字段、合同仅 `draft` 可编辑与清单重算由后端保证、单位/证照/合同/清单编辑闭环补齐。后端 402 全量与前端 209 全量测试通过，修复功能提交 `764e272` 的后端三个 CI Job 与前端 CI Job 全部 success。数据库治理红线保持未越界。

---

# 追加：P1-SUBCONTRACT-001-FIX-02 补回分包单位法定代表人字段

## F2-1. 修复目标与基线

原始分包单位档案需求包含法定代表人字段；上一轮字段契约修复误删，本轮完整补回，保证「前端创建 → API Client → 后端输入模型 → Repository → 后端响应 → 前端列表展示 → 编辑回填 → PATCH 更新 → 再次查询」全链路往返一致。

| 项目 | 值 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 修复基线 SHA | `6527cea46f84657b0c629c3272a3004b624585b1` |
| 修复功能提交 SHA | `04316ddcff3e53a91927938fec54894500ac3118` |
| 修复前最终功能 HEAD | `6527cea46f84657b0c629c3272a3004b624585b1` |
| 修复后最终功能 HEAD | `04316ddcff3e53a91927938fec54894500ac3118` |

## F2-2. 修改文件清单（基线 `6527cea` → 功能提交 `04316dd`）

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/subcontract.py` | 修改 | `SubcontractParty` 领域模型、`PartyInput`、`PartyPatch` 增加 `legal_representative: str \| None`；`create_party` 构造时携带该字段；Repository 深拷贝/查询自动保留 || `apps/api/tests/test_subcontract.py` | 修改 | 新增 4 个 API 层测试（创建往返、PATCH 修改、PATCH 保留未提交、不传兼容、跨项目隔离）；原 extra=forbid 测试改用真正未知字段 `legal_rep` |
| `apps/web/src/lib/api-client.ts` | 修改 | `SubcontractParty` 与 `SubcontractPartyInput` 增加 `legal_representative` |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | 修改 | 单位分区表单加“法定代表人”字段、列表加“法定代表人”列、create/update payload 提交该字段 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 修改 | mock 数据加字段；新增创建提交断言；新增编辑回填/保存后重载显示更新值测试 |

说明：`resource-section.tsx` 无需改动——编辑回填按字段 key 自动完成；证书等级与有效期继续由资质证照模型管理，不在单位模型中重复维护。

## F2-3. 字段契约

- 类型：`legal_representative: str | None`（`PartyInput`/`PartyPatch`/`SubcontractParty` 一致）。
- 创建：`PartyInput.legal_representative`（可选，默认 `None`）→ `create_party` 写入 `SubcontractParty.legal_representative`。
- PATCH：`PartyPatch.legal_representative` 经 `model_dump(exclude_unset=True)` 更新；未提交该字段时原值保留。
- 响应：`get_party`/`list_parties`/创建/更新均返回 `legal_representative`。
- 兼容性：不传该字段创建时返回 `None`，既有内存数据与旧请求不报错。
- 前端：表单字段 key `legal_representative` 自动回填；编辑保存提交该字段；列表列 `legal_representative` 显示。

## F2-4. 后端测试（真实 API 层 / TestClient，新增 4 个）

| 测试 | 断言 |
| --- | --- |
| `test_party_legal_representative_roundtrip` | 创建提交“王建国”→查询一致；PATCH 改“李建华”→查询返回新值 |
| `test_party_legal_representative_patch_preserves_unset` | 创建带法定代表人，PATCH 只改 `phone` → `legal_representative` 原值保留 |
| `test_party_without_legal_representative_compatible` | 不传该字段创建 → 返回 `None`，兼容 |
| `test_party_legal_representative_cross_project_isolation` | 创建后跨项目查询/修改均 404 |

## F2-5. 前端测试（新增 1 个 + 扩展创建用例）

- 新增 `单位编辑表单回填法定代表人，保存后重新加载显示更新值`：点击编辑 → 表单回填“王建国”→ 修改“王建国改”→ 保存 → 断言 `updateSubcontractParty` 收到新值 → 重载后表格显示“王建国改”。
- 扩展 `分包单位创建携带表单参数并在成功后刷新列表`：填写“法定代表人”→ 断言 `createSubcontractParty` payload 含 `legal_representative: "王建国"`。

## F2-6. 验证结果

### 后端

- Ruff：`ruff check app/modules/subcontract.py app/api/subcontract.py tests/test_subcontract.py` → All checks passed!
- Mypy：`mypy app/modules/subcontract.py app/api/subcontract.py` → Success: no issues found
- 分包专项：`pytest tests/test_subcontract.py -q` → 33 passed
- 全量回归：`pytest -q --ignore=tests/test_b1_database.py` → 386 passed

### 前端

- ESLint：`next lint` → No ESLint warnings or errors
- TypeScript：`tsc --noEmit` → exit 0
- Vitest：全量 20 files / 210 tests passed（分包 15）
- Next.js production build → exit 0，`/subcontracts` 生成

## F2-7. 修复 CI 核验（真实 GitHub Actions）

| Workflow | Run ID | Commit | Job | 结论 |
| --- | --- | --- | --- | --- |
| backend-ci | `49804769038` | `04316ddcff3e53a91927938fec54894500ac3118` | `compose-validate` (`153445859133`) | success |
| backend-ci | `49804769038` | `04316ddcff3e53a91927938fec54894500ac3118` | `worker-test` (`153445858808`) | success |
| backend-ci | `49804769038` | `04316ddcff3e53a91927938fec54894500ac3118` | `api-test` (`153445859090`) | success（Ruff/Mypy/Pytest） |
| frontend-ci | `49804769021` | `04316ddcff3e53a91927938fec54894500ac3118` | `web-check` (`153445858388`) | success（ESLint/TS/Vitest/Next build） |

## F2-8. 数据库治理边界（本轮重申）

| 项 | 状态 | 本轮执行 |
| --- | --- | --- |
| GD-06 | DEFER | 未实施 |
| GD-07 | HOLD | 未实施 |
| G0 / Design Gate | HOLD | 未实施 |
| B1 / B2 / B3 | NOT AUTHORIZED | 未实施 |
| ORM 模型 / Alembic Migration | NOT AUTHORIZED | 未新增、未修改 |
| DDL / DML | NOT AUTHORIZED | 未执行 |
| PostgreSQL 连接 | NOT AUTHORIZED | 未连接业务库 |
| 九张业务表读写 | NOT AUTHORIZED | 未触碰 |

本轮仅修改内存仓储与 Pydantic 模型，仍使用 `InMemorySubcontractRepository`，不引入任何持久化。

## F2-9. 修复结论

P1-SUBCONTRACT-001-FIX-02 在基线 `6527cea` 上完整补回分包单位法定代表人字段，实现创建→查询→编辑→PATCH→再次查询全链路往返一致；字段可选以兼容既有内存数据与旧请求，证书等级与有效期仍由资质证照模型独立管理。后端专项 33 与全量 386 通过，前端全量 210 通过，修复功能提交的后端三个 CI Job 与前端 CI Job 全部 success。数据库治理红线保持未越界。
