# P1-INTEGRATION-040 交付报告：分包计量与结算付款证据追溯

## 1. 任务目标

建立分包业务只读证据链：**分包合同 → 分包工程量清单 → 分包计量申报 → 审核与确认 → 付款记录**，让项目负责人能够核对付款记录的真实计量依据。

## 2. 开始前的代码定位结论（真实结构）

| 模块 | 真实能力 | 本轮是否复用 |
| --- | --- | --- |
| `apps/api/app/modules/subcontract.py` | 分包单位、合同、清单、进退场、计量（含 `wbs_task_id`、`correction_of`、状态机 `submitted/reviewed/approved/confirmed/returned/rejected/voided`）、付款申请（`SubcontractPayment.measurement_ids`，创建时校验**同合同 + 已确认**） | **是**，本轮在其上增加只读证据追溯 |
| `apps/api/app/modules/settlement.py` | **业主侧**计量/结算/支付（`pd.measurements` 为自身计量体系） | **否**，与分包计量无关联，不能复用 |

**关键判断**：分包模块**没有独立的「结算」实体**。经与负责人确认，本轮范围为「只做只读证据追溯」，以既有 `SubcontractPayment`（付款申请）作为追溯起点，追溯其已登记的 `measurement_ids`，不新增结算实体、不改状态机、不写任何业务数据。

## 3. 实现范围

### 3.1 后端：只读证据追溯

`InMemorySubcontractRepository.payment_evidence(project_id, payment_id) -> PaymentEvidence`：

- 仅按付款记录中**已登记的 `measurement_ids`** 精确追溯，**不按合同、金额或日期推测**缺失关联；
- 关联链：付款申请 → 计量记录 → 合同 / 清单（编码、名称、单位）/ WBS 任务 / 计量期间 / 申报日期；
- 状态口径：**只有 `status == "confirmed"` 的计量** `is_confirmed_basis=True`；`submitted`/`reviewed`/`approved`/`returned`/`rejected`/`voided` 保留真实状态，不作为已确认依据；
- 更正计量：保留 `correction_of` / `correction_of_code`，原记录与更正记录分别展示，**不重复累计**为两份有效依据；
- 缺失来源：付款未登记 `measurement_ids` 时 `source_linked=False`，`traceability` 明确「来源未关联」；
- 无法核实：来源计量不存在时标记 `resolved=False`、`status="unresolved"`、`note="来源计量记录不存在，无法核实"`；来源计量与当前付款合同不一致时同样标记「无法核实」；
- 只读：全程只在 `self._lock` 内读取快照，不修改付款、计量、合同、清单、WBS 记录。

### 3.2 后端：API

新增 `GET /api/v1/projects/{project_id}/subcontracts/payments/{payment_id}/evidence`，沿用现有 `result()` envelope 与 `_ensure_project()` 项目校验；付款不存在或跨项目时返回 404。

### 3.3 前端

`apps/web/src/app/(app)/subcontracts/sections.tsx` 在「付款申请与应付台账」分区下新增 `PaymentEvidencePanel`：

- 付款申请选择器（按 `code` + 状态显示）；
- 付款概览：合同编号/名称、分包单位、付款状态、申请金额、应付净额、计量依据数量、已确认计量依据数量（已确认用 `text-emerald-600`，无已确认用 `text-amber-600`）；
- 追溯明细表：计量编号、清单编码/名称、WBS 任务、期间、确认工程量、确认金额、状态（已确认计量依据 / 非已确认依据）、更正来源；
- 非 confirmed 记录确认量与金额显示「未确认」；`resolved=False` 显示「无法核实：{note}」；
- 来源未关联时显示 `role="note"` 提示；有关联但无已确认计量时显示「尚无已确认计量」；
- 空选择显示「请选择付款申请查看计量依据追溯」；
- 加载失败显示 `role="alert"` 错误与「重试查询付款计量依据」按钮，**不静默显示为空**；
- 竞态隔离：请求按 `cancelled` 标记丢弃迟到响应；项目切换时重置选择与旧证据（面板按 `projectId` 重新挂载）；
- **不新增任何结算确认、付款审批或编辑入口**。

## 4. 文件清单

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/modules/subcontract.py` | 新增 `PaymentEvidenceMeasurement`、`PaymentEvidence` 模型；Protocol 与实现新增 `payment_evidence()` |
| `apps/api/app/api/subcontract.py` | 新增 `GET /payments/{payment_id}/evidence` 路由 |
| `apps/api/tests/test_subcontract_payment_evidence_040.py` | 新增专项测试 15 项 |
| `apps/web/src/lib/api-client.ts` | 新增 `SubcontractPaymentEvidence*` 类型与 `getSubcontractPaymentEvidence()` |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | 新增 `PaymentEvidencePanel`，拆分 `PaymentLedgerSection` 并接入 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 新增夹具 `paymentEvidence()` 与专项测试 10 项 |

未新增数据库表、ORM、Alembic Migration、索引、触发器或 RLS；未修改既有迁移文件；未触碰 B1/B2/B3 数据库授权边界；未引入新的认证/RBAC 假设。

## 5. 接口变化

### 5.1 `GET /api/v1/projects/{project_id}/subcontracts/payments/{payment_id}/evidence`（新增，只读）

```json
{
  "data": {
    "payment_id": "...", "payment_code": "SUB-PAY-001",
    "project_id": "...", "contract_id": "...", "contract_code": "SUB-C-001",
    "contract_name": "主体施工分包合同", "party_name": "华建分包",
    "term_name": "进度款", "amount": "50000.00", "net_amount": "48000.00",
    "status": "draft", "apply_date": "2026-12-01",
    "measurement_count": 1, "confirmed_basis_count": 1, "unresolved_count": 0,
    "correction_count": 0, "has_confirmed_basis": true, "source_linked": true,
    "measurements": [
      {
        "measurement_id": "...", "measurement_code": "SUB-M-001",
        "contract_id": "...", "item_id": "...", "item_code": "BOQ-001",
        "item_name": "土方开挖", "unit": "m3", "wbs_task_id": "wbs-...",
        "period": "2026-11", "declared_date": "2026-11-30",
        "declared_quantity": "100.000", "reviewed_quantity": "100.000",
        "confirmed_quantity": "100.000", "confirmed_amount": "50000.00",
        "status": "confirmed", "is_confirmed_basis": true,
        "correction_of": null, "correction_of_code": "",
        "is_correction": false, "resolved": true, "note": ""
      }
    ],
    "traceability": "付款申请关联 1 条计量记录，其中 1 条为已确认计量依据；…"
  }
}
```

既有接口、envelope、分页均未变化。`POST /payments` 原有的「同合同 + 已确认」校验保持不变。

## 6. 测试

### 6.1 后端专项（新增）

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_subcontract_payment_evidence_040.py -q -p no:warnings -o addopts=""
```

结果：**15 passed**。覆盖：已确认计量正确追溯；未确认计量不冒充依据；`reviewed/returned/rejected` 保留真实状态（参数化）；来源未关联；更正关系保留；来源不存在标记无法核实；跨合同拒绝；跨项目拒绝；重复提交幂等；证据查询不改原始数据；付款不存在 404；跨项目付款 404；仓储项目隔离与深拷贝保护。

### 6.2 回归

```powershell
& .venv/Scripts/python.exe -m pytest tests/test_subcontract.py tests/test_subcontract_measurement_evidence_039.py tests/test_schedule.py tests/test_settlement.py tests/test_site_log_subcontract_link.py -q -p no:warnings -o addopts=""
```

结果：**259 passed**。

### 6.3 后端全量

```powershell
& .venv/Scripts/python.exe -m pytest -p no:warnings --tb=short -q -o addopts="" `
  --ignore=tests/test_b1_database.py --ignore=tests/test_infra_connections.py `
  --deselect tests/test_health.py::test_readiness_checks_real_dependencies
```

结果：**1408 passed, 1 deselected**（上一基线 1393，本轮新增 15 项）。本机无 PostgreSQL/Redis，外部依赖用例以 CI 结果为准（CI api-test 全量通过）。

### 6.4 静态检查

| 检查 | 结果 |
| --- | --- |
| Ruff `check app tests` | All checks passed |
| Mypy `app` | Success: no issues found in 72 source files |

### 6.5 前端

| 检查 | 结果 |
| --- | --- |
| 分包专项（`subcontract-workspace.test.tsx`） | **25 passed**（新增 10 项） |
| 前端全量 `vitest run` | **43 files / 746 tests passed**（基线 736，新增 10） |
| ESLint `.` | 通过（exit 0） |
| TypeScript `tsc --noEmit` | 通过（exit 0） |
| Next.js Build | 通过 |

前端专项覆盖：已确认依据展示；只读无编辑/审批入口；来源未关联；未确认计量显示为非已确认依据；更正来源关联；无法核实标记；未选择时提示；错误与重试；付款切换迟到响应隔离；项目切换清空旧证据。

## 7. Git 与 CI

| 项 | 值 |
| --- | --- |
| 功能提交 | `b325e7d` — `feat(subcontract): link measurement settlement payment evidence (P1-INTEGRATION-040)` |
| 报告提交 | 见本轮报告提交（`docs(reports): add P1-INTEGRATION-040 delivery report`） |
| backend-ci Run ID | `52061146447`（attempt 1，conclusion: success） |
| backend-ci Jobs | api-test: success / worker-test: success / compose-validate: success |
| frontend-ci Run ID | `52061146527`（attempt 1，conclusion: success） |
| frontend-ci Jobs | web-check: success |

## 8. 未覆盖事项与真实限制

1. **分包模块没有独立结算实体**：本轮以付款申请（`SubcontractPayment`）作为追溯起点；若后续需要结算单层级（结算 → 明细 → 付款），需单独立项。
2. 既有 `POST /payments` 只校验「同合同 + 已确认」，未校验清单一致性；证据区对「来源计量与付款合同不一致」的情况标记为「无法核实」，但**未修改**既有创建校验（属于既有业务规则，本轮不改状态机）。
3. 未设计跨记录净额累计规则：原记录与更正记录分别展示，`confirmed_amount` 不做自动扣减。
4. 历史付款若未登记 `measurement_ids`，只能显示「来源未关联」，本轮不提供批量回填。
5. 付款状态机（`draft` → …）与金额规则（税费、质保金、预付款抵扣等）未做任何变更或新增。
6. 本机无 PostgreSQL/Redis，`test_b1_database.py`、`test_infra_connections.py`、`test_health.py::test_readiness_checks_real_dependencies` 未在本机执行；由 CI api-test 覆盖全量。

## 9. 数据治理边界

- 未新增或修改 ORM、业务表、索引、触发器、RLS。
- 未新增 Alembic migration，未执行 upgrade/downgrade。
- 未连接未经授权的业务数据库；CI 数据库为临时实例，不作为生产验证结论。
- 未改变现有治理状态或历史数据库处置决定。
- 未自动生成付款申请、未自动付款、未自动确认结算、未把计量金额记入实际成本。

---

## 附录 A：FIX-01 打通付款申请与已确认计量的前端关联

### A.1 验收发现的问题

后端已具备 `PaymentInput.measurement_ids`、`SubcontractPayment.measurement_ids`、`create_payment()` 的同合同+已确认校验及 `GET /payments/{payment_id}/evidence` 只读追溯接口，但前端：

- `paymentFields` 没有计量依据选择字段；
- `PaymentLedgerSection` 的 `createSubcontractPayment()` 请求未传 `measurement_ids`。

导致页面新建的付款申请无法建立计量关联，追溯面板只能显示「来源未关联」。

### A.2 修复内容

| 文件 | 变更 |
| --- | --- |
| `apps/web/src/app/(app)/subcontracts/resource-section.tsx` | `ResourceSectionProps` 新增可选 `renderFields?: (values) => ReactNode`，在通用表单字段下方追加自定义内容；未配置时不渲染，其他 ResourceSection 行为不变 |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | `PaymentLedgerSection` 新增已选计量状态与 `confirmedMeasurements()`；`renderFields` 渲染「计量依据（本合同已确认计量）」多选；`create` 传入 `measurement_ids`；项目切换时清空已选 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 夹具新增一条 `confirmed` 计量 `measure-2 / SUB-M-002`；新增专项测试 6 项 |

行为规则：

1. 仅展示**当前付款合同下 `status === "confirmed"`** 的计量记录，非 confirmed 记录不渲染复选框。
2. 支持多选；提交时再次按合同与 confirmed 过滤，避免残留跨合同 ID。
3. 合同切换后不属于新合同的已选计量不再显示，提交时被过滤为空。
4. 创建请求始终传 `measurement_ids` 数组（未选择时为 `[]`）。
5. 未选择时表单显示 `role="note"` 提示「该付款申请将不会登记计量来源，追溯面板会显示“来源未关联”」，不伪装为已追溯。
6. 后端 `create_payment()` 的同合同 + 已确认校验保持为最终防线，未新增或放宽任何后端规则。
7. 创建成功后清空已选，追溯面板可通过选择该付款读取所选记录。

### A.3 测试结果

| 检查 | 结果 |
| --- | --- |
| 分包前端专项 `subcontract-workspace.test.tsx` | **31 passed**（040 原有 25 + FIX-01 新增 6） |
| 前端全量 `vitest run` | **43 files / 752 tests passed**（040 基线 746，新增 6） |
| ESLint `.` | 通过（exit 0） |
| TypeScript `tsc --noEmit` | 通过（exit 0） |
| Next.js Build | 通过 |
| 后端回归 `test_subcontract.py` + `test_subcontract_payment_evidence_040.py` + `test_subcontract_measurement_evidence_039.py` | **72 passed** |

FIX-01 前端专项覆盖：只展示当前合同已确认计量；非 confirmed 不可选；多选并传递 `measurement_ids`；合同切换清空不匹配已选；未选择时兼容并提示来源未关联；创建成功后追溯面板展示所选记录；项目切换后表单已选清空。

### A.4 Git 与 CI

| 项 | 值 |
| --- | --- |
| FIX-01 提交 | `5b9f7dd` — `fix(subcontract): connect payment form to measurement evidence` |
| FIX-01 报告提交 | 见本轮报告提交 |
| frontend-ci Run ID | `52063358781`（conclusion: success，web-check: success） |
| backend-ci | 本轮仅修改前端文件，未触发 backend-ci；后端回归以本机专项与 040 基线 CI（`52061146447`）为准 |

### A.5 FIX-01 遗留限制

1. 前端多选仅作为便捷入口，最终校验仍由后端 `create_payment()` 决定；后端未新增任何规则。
2. 多选控件为付款分区专用（通过 `renderFields` 插槽），未扩展通用表单为多选字段。
3. 已创建付款不支持在页面补录计量来源，本轮不提供该编辑能力。

---

## 附录 B：FIX-02 合同切换时彻底清理付款计量选择

### B.1 问题

FIX-01 只在渲染与提交时按当前合同过滤 `selectedMeasurementIds`，未真正清理状态：从合同 A 切到合同 B 再切回 A 时，A 的旧选择会重新出现为已选状态（隐藏残留）。

### B.2 修复内容

| 文件 | 变更 |
| --- | --- |
| `apps/web/src/app/(app)/subcontracts/resource-section.tsx` | `ResourceSectionProps` 新增可选 `onFieldChange?: (name, value) => void`；通用表单字段 `onChange` 中先更新表单值、清空错误，再调用该回调。未配置时不产生任何额外行为 |
| `apps/web/src/app/(app)/subcontracts/sections.tsx` | `PaymentLedgerSection` 用 `useRef` 记录表单当前合同 `formContractId`；`onFieldChange` 在 `contract_id` 实际变化时立即 `setSelectedMeasurementIds([])`；合同由 `fixed` 固定时 `formContractId` 恒为固定合同，无切换入口，行为不变 |
| `apps/web/tests/components/subcontract-workspace.test.tsx` | 新增 FIX-02 专项测试 2 项（合同切换立即清空 + 切回不恢复；合同 B 重新选择只提交 B 的计量） |

行为规则：

1. 付款合同变化时**立即清空**全部已选计量，不保留隐藏的旧合同 ID。
2. 切回原合同后原选择**不再恢复**，需重新选择。
3. 新合同只能选择该合同下 `status === "confirmed"` 的计量。
4. 合同由 `fixed` 固定时不存在切换入口，`onFieldChange` 不会被触发。
5. 创建时仍按当前合同与 `confirmed` 二次过滤 `measurement_ids`，后端 `create_payment()` 校验保持最终防线。
6. 项目切换继续清空选择状态。
7. 未修改后端校验、付款状态机、金额计算与证据追溯接口。

### B.3 测试覆盖

| 要求 | 测试用例 |
| --- | --- |
| A 选择后切 B 立即清空 | `合同切换后立即清空原合同选择，切回不恢复` |
| 从 B 切回 A 不恢复 | 同上（切回后断言 `not.toBeChecked` 且出现「不会登记计量来源」） |
| 合同 B 重新选择只提交 B 的 ID | `合同 B 重新选择后提交只包含 B 的计量 ID` |
| 切换后非当前合同计量不可提交 | `合同切换后清空不属于新合同的已选计量`（FIX-01）+ 上述两项 |
| 项目切换清空全部已选 | `项目切换后清空付款表单已选计量依据` |
| 未选择时传 `measurement_ids: []` 兼容 | `未选择计量时仍可创建，并提示来源未关联` |
| 其他 ResourceSection 不受影响 | 同文件 9 处其他分区（计量申报、分包商、变更等）的新增/编辑交互用例全部通过 |

### B.4 执行结果

| 检查 | 结果 |
| --- | --- |
| 分包前端专项 `subcontract-workspace.test.tsx` | **33 passed**（FIX-01 基线 31 + FIX-02 新增 2） |
| 前端全量 `vitest run` | **43 files / 754 tests passed**（FIX-01 基线 752） |
| ESLint `.` | 通过（exit 0） |
| TypeScript `tsc --noEmit` | 通过（exit 0） |
| Next.js production build | 通过（exit 0） |
| 后端回归 `test_subcontract.py` + `test_subcontract_payment_evidence_040.py` + `test_subcontract_measurement_evidence_039.py` | **72 passed** |

### B.5 Git 与 CI

| 项 | 值 |
| --- | --- |
| FIX-02 功能提交 | `18492cb` — `fix(subcontract): clear measurement selection on contract change` |
| FIX-02 报告提交 | 见本轮报告提交 |
| frontend-ci Run ID | `52064571693`（attempt 1，conclusion: success） |
| frontend-ci Jobs | web-check: success |
| backend-ci | 本轮仅修改前端文件，未触发 backend-ci；后端回归以本机 72 项专项为准 |

### B.6 FIX-02 遗留限制

1. `onFieldChange` 为通用表单的最小通知能力，仅在字段实际编辑时触发；以编程方式批量重置表单（`startEdit` / 提交后重置）不触发该回调。
2. 编辑既有付款申请时不存在合同切换，计量依据多选仅作用于新增表单。


