# P1-INTEGRATION-041 交付报告：分包已登记支付转专业分包费成本草稿

## 1. 实际实现的业务流程

```
分包合同 → 分包计量（已确认） → 付款申请 → 审批 → 已登记支付（paid）
        →【用户显式点击「转为成本草稿」】→ 专业分包费成本支出（draft）
        →【用户进入成本模块显式确认】→ 已确认实际支出（confirmed）
```

- 转换**只能由用户显式发起**，不自动记账、不自动确认。
- 转换只**追加**一条转换关联记录并创建一条成本支出草稿；分包侧的付款申请、计量、合同、
  分包单位记录**不被修改**（专项测试断言转换前后付款记录完全一致）。
- 生成成本支出后**不会**自动确认、不会生成银行支付或到账凭证、不会写 WBS 分摊。

本轮复用既有架构，不改变任何既有入口：付款审批、支付登记、计量审核、劳务工资转成本、
成本确认流程均保持原样。

## 2. 金额和日期口径

| 项目 | 口径 |
| --- | --- |
| 成本草稿金额 | 分包付款 `net_amount`（登记支付净额） |
| `amount` | 原付款申请金额，**仅作来源快照**，不参与计算 |
| 各项扣款 | `retention_deduction` / `bond_deduction` / `advance_deduction` / `other_deduction` 分别保留原始快照，**不再次计入**成本 |
| 精度 | 统一 `Decimal`，两位小数，`ROUND_HALF_UP`（`CENT = Decimal("0.01")`） |
| 成本日期 | `spent_on = paid_at.date()` |
| `paid_at` 缺失 | 直接拒绝转换，**不回退**申请日期或当前日期 |
| 前端 | 不计算、不提交金额；请求体只接受 `payment_id` / `request_id` / `note`（`extra="forbid"`） |

不使用合同金额、累计计量金额或确认计量金额代替实际登记支付金额。
专项测试用 `1000.00 − 30 − 20 − 50 − 10 = 890.00` 验证取净额而非申请金额。

**口径声明**：分包模块的 `paid` 只是系统内部登记支付状态，**不代表银行实际到账或银行流水已核验**。
该声明同时出现在预览汇总 `boundary`、成本支出 `description`、转换成功提示与确认弹窗中。

## 3. 成本科目

- 只使用项目现有**启用**科目：`subject_type == "subcontract"`（专业分包费）；
- 按 `(level, code)` 排序取第一条启用科目，结果稳定；
- 科目不存在 → 明确提示「项目尚未配置专业分包费科目」；
- 科目全部停用 → 明确提示「项目专业分包费科目已停用」；
- **不自动创建科目，不回退** `labor_service` / `other` 或其他科目（专项测试断言科目列表不变）。

## 4. 成本状态

固定 `status = "draft"`；不自动确认。专项测试断言 `status == "draft"`、`confirmed_at is None`。

## 5. 来源指纹字段（FIX-01 扩展为付款 + 合同 + 分包单位）

`source_fingerprint = sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))`，
payload 分三组，只覆盖影响成本事实的关键项：

```
payment:  contract_id, term_name, amount,
          retention_deduction, bond_deduction, advance_deduction, other_deduction,
          net_amount, status, paid_at, payment_reference, measurement_ids
contract: id, code, name, party_id
party:    id, code, name
```

- 金额按分规范化为字符串、`datetime` 用 `isoformat()`，避免浮点与序列化差异。
- 合同 / 分包单位不存在时对应分组为 `null`，因此**来源被删除同样改变指纹**。
- 转换时付款、合同、分包单位在同一把 `RLock` 临界区内连续读取，用同一时点数据生成指纹；
  查询转换记录时重新读取当前三份记录并重算指纹。
- 备注、联系人、更新时间等不影响成本事实的字段**不参与**指纹，避免无意义的来源变更告警。

任一情况均返回 `source_changed = true`：付款不存在 / 合同不存在 / 分包单位不存在 /
付款关联合同变化 / 合同关键字段变化 / 分包单位关键字段变化 / 付款原有指纹字段变化。
该标记仍然只是**派生显示**：不修改历史快照、不修改已生成成本支出、不修改付款记录，
已转换付款再次转换仍返回 409。

## 6. 转换记录保存的完整来源快照

`project_id, request_id, payment_id, payment_code, payment_status, contract_id, contract_code,
contract_name, party_id, party_name, term_name, amount, retention_deduction, bond_deduction,
advance_deduction, other_deduction, net_amount, paid_at, payment_reference, measurement_ids,
spent_on, expense_id, expense_code, expense_status, subject_id, subject_code, subject_name,
source_fingerprint, source_changed, note, created_at`

快照不可变：查询转换记录时重新读取当前付款、合同、分包单位并重算指纹，只把 `source_changed` 作为**派生视图**
返回，不写回历史快照。

## 7. 幂等和并发实现

- **单付款唯一**：同一付款申请只允许成功转换一次；再次转换返回 409。
- **`request_id` 重放**：同一 `request_id` + 相同参数返回原转换结果（`idempotent_replay=true`，
  HTTP 201），不重复创建成本支出。
- **参数冲突**：同一 `request_id` 但参数不同返回 422（`request_id 已存在但请求参数不同`）。
- **并发**：唯一性判断、成本支出创建、关联记录追加、`request_id` 指纹登记全部在**同一把 `RLock`**
  临界区内完成，不同 `request_id` 并发转换同一付款最多产生一条成本支出（6 线程并发测试验证）。
- **不依赖前端按钮禁用**：防重在后端仓储层，前端禁用只是体验层保护。

## 8. 失败回滚策略

成本支出创建与关联记录追加跨两个仓储，**不是数据库事务**。本轮采用**明确的补偿回滚**：

```
create_expense(...)            # 先创建成本支出
append(record) + 登记指纹       # 再追加关联记录
except Exception:
    costs.delete_expense(project_id, expense_id)   # 补偿：删除本次刚创建的成本支出
    raise
```

- 故障注入测试（`test_failure_appending_record_rolls_back_expense`）强制关联追加抛错，断言：
  成本支出被回滚（支出列表为空）、转换记录为空、预览恢复为 `convertible`、随后正常转换只产生一条支出。
- 回滚只删除**草稿**支出；已确认支出受 `delete_expense` 既有保护（专项测试验证）。
- 不宣称数据库级原子性，报告与代码注释均标注为「补偿回滚」。

## 9. 来源变更检测

查询转换记录时重新通过分包仓储的**一致快照**（FIX-02）读取当前付款、合同、分包单位并重算指纹；不一致则：

- 预览行 `status = "source_changed"`、`source_changed = true`、`reason` 明确提示「请通过成本更正流程处理差异」；
- **不修改**已生成成本支出、**不删除**历史转换记录、**不允许**再次转换同一付款（409）；
- 前端转换记录列表展示「来源已变更」`role="note"` 警告。

## 10. API 清单

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/projects/{project_id}/subcontract-costs` | 转换预览与汇总（可选 `contract_id` 过滤） |
| GET | `/api/v1/projects/{project_id}/subcontract-costs/conversions` | 转换关联记录（`limit/page/cursor` 分页） |
| POST | `/api/v1/projects/{project_id}/subcontract-costs/conversions` | 显式执行单条付款转换，201 |

请求体严格只允许 `payment_id`、`request_id`、`note`；金额、科目、成本日期全部由后端读取计算。
项目不存在或跨项目付款 ID 返回 404；准入不通过返回 422；重复转换 / 来源变更后重转返回 409。

预览汇总字段：`rows`、`convertible_count`、`converted_count`、`source_changed_count`、
`not_convertible_count`、`convertible_amount`、`subcontract_subject_id/code/name`、
`subcontract_subject_missing_reason`、`amount_rule`、`date_rule`、`boundary`。

## 11. 前端交互

`apps/web/src/app/(app)/subcontracts/sections.tsx` 在「付款申请与应付台账」分区下新增独立操作区
`PaymentCostConversionSection`（`role="region"` `aria-label="分包付款转成本"`）：

- 汇总：可转换付款数、已转换付款数、来源已变更数、不可转换付款数、可转换金额、目标科目与口径说明；
- 列表：付款编号、合同及分包单位、登记支付净额、登记支付日期、转换状态与不可转换原因、成本草稿编号；
- **只有 `convertible` 显示「转为成本草稿」按钮**；
- 确认弹窗展示：来源付款编号、登记支付净额、目标成本科目、成本日期、生成结果为 `draft`、
  不代表银行到账、不会自动确认成本；
- 转换成功后刷新预览与转换记录，提示成本草稿编号、金额、科目、成本日期，并再次说明需在成本模块确认；
- 加载状态（`role="status"`）、空状态、错误提示与「重试查询转换预览」、转换失败提示（确认弹窗保持打开，重试复用同一 `request_id`）；
- 防重复点击（提交中按钮禁用 + `pending` 判重）；
- 项目切换清空确认弹窗与操作状态，预览按新项目重载；迟到响应用 `cancelled` 标记丢弃，不污染新项目；
- 来源已变更警告；没有专业分包费科目时展示阻断原因并隐藏按钮；
- 转换记录列表展示付款编号 → 成本草稿编号，可追溯。

**未修改**现有付款审批、支付登记、计量审核等业务入口。

## 12. 测试用例与真实执行结果

### 12.1 后端专项 `apps/api/tests/test_subcontract_cost_integration_041.py`（真实 FastAPI TestClient）

| 组 | 用例 |
| --- | --- |
| 准入 | `test_paid_payment_with_paid_at_is_convertible`；`test_non_paid_status_rejected[draft/submitted/approved/rejected]`（参数化 4 项）；`test_voided_payment_rejected`；`test_missing_paid_at_rejected`；`test_non_positive_net_amount_rejected`；`test_missing_subcontract_subject_fails`；`test_inactive_subcontract_subject_fails` |
| 关联 | `test_missing_contract_rejected`；`test_missing_party_rejected` |
| 金额与日期 | `test_uses_net_amount_not_amount`；`test_deductions_kept_as_snapshot_without_double_counting`；`test_spent_on_equals_paid_at_date`；`test_missing_paid_at_never_falls_back_to_apply_date`；`test_decimal_precision_and_round_half_up`；`test_payment_source_not_modified` |
| 幂等并发 | `test_duplicate_conversion_rejected`；`test_same_request_id_replay_returns_original`；`test_same_request_id_different_payload_rejected`；`test_concurrent_same_request_id_creates_once`；`test_concurrent_different_request_ids_create_once`；`test_failure_appending_record_rolls_back_expense`（故障注入） |
| 来源与隔离 | `test_source_change_marks_source_changed`；`test_source_change_does_not_touch_expense`；`test_source_change_blocks_reconversion`；`test_cross_project_payment_rejected`；`test_project_isolation`；`test_conversion_keeps_full_source_snapshot` |
| FIX-01 合同/分包单位来源变更 | `test_contract_name_change_marks_source_changed`；`test_contract_code_change_marks_source_changed`；`test_contract_party_change_marks_source_changed`；`test_party_name_change_marks_source_changed`（经真实 PATCH 接口）；`test_party_code_change_marks_source_changed`；`test_party_deleted_marks_source_changed`；`test_contract_deleted_marks_source_changed`；`test_unrelated_field_changes_do_not_mark_source_changed`（备注/联系人/更新时间不触发）；`test_fingerprint_covers_contract_and_party`（单元层字段覆盖） |
| 其他 | `test_expense_is_draft_and_not_confirmed`；`test_request_body_rejects_extra_fields`；`test_preview_filter_by_contract`；`test_unknown_project_returns_404`；`test_fingerprint_ignores_unrelated_fields`；`test_delete_expense_guard_rejects_confirmed` |

**结果：45 passed**（FIX-01 新增 9 项）

FIX-01 的每项来源变更测试都断言同一组不变量：预览与转换记录 `source_changed=true`、
已生成成本支出不变、历史转换快照不被改写、再次转换返回 409 且不产生第二条支出。

**修复有效性验证**：临时回退 `subcontract_cost.py` 到修复前版本后，上述 9 项中
有 8 项失败（单元层指纹测试在旧签名下也失败），恢复修复后全部通过——
证明这些测试确实覆盖了本次缺陷，而非在旧实现上自然通过。

### 12.2 FIX-02 一致快照读取

#### 快照锁的归属

来源快照由**分包仓储自己**提供，并在**分包仓储自己的数据锁内**完成读取：

```python
# apps/api/app/modules/subcontract.py
class InMemorySubcontractRepository:
    def payment_source_snapshot(self, project_id: str, payment_id: str) -> PaymentSourceSnapshot:
        with self._lock:                      # 分包仓储自己的锁
            pd = self._pd(project_id)
            payment = pd.payments.get(payment_id)          # 指定付款
            if payment is None:
                raise NotFoundError("付款申请不存在")
            contract = pd.contracts.get(payment.contract_id)  # 付款对应合同
            party = pd.parties.get(contract.party_id) if contract is not None else None
            return PaymentSourceSnapshot(
                payment=payment.model_copy(deep=True),
                contract=None if contract is None else contract.model_copy(deep=True),
                party=None if party is None else party.model_copy(deep=True),
            )
```

- 付款、合同、分包单位**三份数据在同一次持锁内读完**，返回的都是深拷贝；
- 分包单位、合同、付款的所有写操作（含经 HTTP 接口的 PATCH/删除）都走同一把 `_lock`，
  因此快照读取与上游写入互斥，不会出现「付款来自旧时点、合同来自新时点」的混合快照；
- `SubcontractRepository` 协议同步声明该方法，转换模块只依赖协议；
- 转换模块**不再**用 `list_payments` / `list_contracts` / `list_parties` 逐条读取拼装来源
  （FIX-02 前 `_current_fingerprint`、`_payment_or_404`、`_links` 已删除）。

#### 转换与查询如何使用这组快照

- `convert`：一次 `payment_source_snapshot` 后，**准入检查**（状态、`paid_at`、净额、
  合同/分包单位缺失、科目）、**成本草稿字段**（`payee`、支出名称、金额、`spent_on`、描述）
  与 **`source_fingerprint`** 全部取自同一组 `payment/contract/party`，不再二次读取；
- `_view`（预览行与转换记录查询）：同样通过该快照重算指纹判断 `source_changed`；
  快照抛 `NotFoundError`（付款已删除）时直接标记 `source_changed=true`。

#### 锁顺序（无反转）

```
项目仓储.get(project_id)
  → 转换仓储 _lock（幂等重放、唯一性判断、记录追加）
      → 分包仓储 _lock（取来源快照，立即释放）
      → 成本仓储 _lock（create_expense / 补偿 delete_expense，立即释放）
```

分包仓储与成本仓储**不会反向回调**转换仓储，转换仓储内的两把上游锁是顺序获取、
各自在调用返回时即释放，因此不存在锁环。转换仓储的锁**不承担**上游数据一致性的责任：
一致性完全由分包仓储快照方法自身的持锁保证（不是「转换仓储持锁 ⇒ 上游一致」）。

#### 并发测试方法（真正控制线程顺序）

`apps/api/tests/test_subcontract_cost_snapshot_041.py`（9 项）不重复跑普通并发，而是：

1. `GatedLock` 包装真实 `RLock`（持锁与可重入语义不变），替换被观察仓储的 `_lock`；
2. 读者线程**一进入临界区**即置位 `reader_inside` 并在锁内挂起（`Event.wait`）；
3. 写线程等待 `reader_inside` 后置位 `writer_ready`，随后**尝试在同一把真实锁上写入**——
   必然阻塞，测试在主线程断言「写入尚未落地」后再放行读者；
4. 读者完成后写线程才拿到锁完成写入，`wrote_first=False` 证明写入无法插入快照读取期间。

| 用例 | 验证点 |
| --- | --- |
| `test_snapshot_blocks_contract_write_during_read` | 快照读取期间合同写入被真实锁阻塞，快照仍为读取时点 |
| `test_contract_changed_after_payment_read_keeps_consistent_snapshot` | 付款读取后、合同读取前改合同：快照不混合，写入事后正常落地 |
| `test_party_changed_after_contract_read_keeps_consistent_snapshot` | 合同读取后、分包单位读取前改分包单位：同样不混合 |
| `test_naive_sequential_reads_produce_mixed_snapshot` | 对照：旧的逐条读取在同一交错下**确实**产生混合快照（证明门控非空转） |
| `test_conversion_record_comes_from_single_snapshot` | 转换记录的付款/合同/分包单位字段与指纹等于同一快照；转换后改合同仍 `source_changed=true` |
| `test_convert_completes_with_same_snapshot_while_writes_pending` | 转换在上游写入待命时完成，记录字段与指纹来自同一时点，事后查询 `source_changed=true` |
| `test_reconversion_uses_snapshot_fingerprint_for_conflict` | 来源变更后重复转换 409；付款删除后快照抛 404、查询转 `source_changed` |
| `test_snapshot_is_deep_copy` | 快照为深拷贝，外部篡改不影响仓储数据 |
| `test_snapshot_models_are_typed` | 快照字段类型与仓储记录一致，可直接用于指纹计算 |

**结果：9 passed**（每项均断言 `wrote_first=False`，即上游写入未在快照读取期间生效）。

#### 保持不变的行为

API 路径与请求体、金额口径（净额、按分、ROUND_HALF_UP）、`spent_on = paid_at` 日期、
科目选择、幂等重放、补偿回滚，以及错误语义（准入失败 422、合同/分包单位/付款缺失 404、
重复转换与来源变更后重转 409）全部不变；FIX-01 的 9 项来源变化测试与原有并发、`request_id`
幂等、失败补偿回滚测试继续通过。

#### 限制

- 快照一致性只在**单进程内**成立：`InMemory` 仓储的锁是进程内 `RLock`，多进程 / 多实例
  （多个 worker 或服务重启后重新加载数据）之间的并发**不在本修复范围内**，需要持久化层
  的真实事务与行锁解决；
- 快照只在读取瞬间一致；读取完成后再发生的上游修改会通过 `source_changed` 暴露，
  不会自动更正已生成的成本草稿。

### 12.3 前端专项 `apps/web/tests/components/subcontract-workspace.test.tsx`（真实 React 组件交互）

1. 只有 convertible 付款显示「转为成本草稿」按钮；
2. 不可转换原因正确显示；
3. 确认后请求只提交 `payment_id` / `request_id`（断言键集合）并展示确认弹窗全部要素；
4. 转换成功展示成本草稿编号并刷新预览；
5. 提交中按钮禁用，重复点击只发送一次；
6. 转换失败展示错误，重试复用同一 `request_id`；
7. 来源已变更警告且不可再次转换；
8. 没有专业分包费科目时明确展示阻断原因；
9. 查询失败展示错误与重试；
10. 空状态；
11. 项目切换清空旧数据、迟到响应不污染新项目。

**结果：该文件 43 passed（原有 33 项 + 041 新增 10 项；FIX-01 无前端改动）**

### 12.4 真实执行汇总

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端 041 专项 | `pytest tests/test_subcontract_cost_integration_041.py` | 45 passed |
| FIX-02 快照专项 | `pytest tests/test_subcontract_cost_snapshot_041.py` | 9 passed |
| 分包模块回归 | `pytest tests/test_subcontract.py tests/test_subcontract_payment_evidence_040.py` | passed |
| 劳务转成本回归 | `pytest tests/test_labor_cost_integration.py` | passed |
| 成本模块回归 | `pytest tests/test_cost.py` | passed（上述回归 + 041 两项专项合计 164 passed） |
| 后端全量 | `pytest tests --ignore=test_b1_database --ignore=test_infra_connections --deselect test_health::test_readiness_checks_real_dependencies` | 1462 passed, 1 deselected |
| Ruff | `ruff check app tests` | All checks passed |
| Mypy | `mypy app` | no issues found in 74 source files |
| 前端专项 | `vitest run tests/components/subcontract-workspace.test.tsx` | 43 passed |
| Vitest 全量 | `vitest run` | 43 files / 764 passed |
| ESLint | `eslint .` | exit 0 |
| TypeScript | `tsc --noEmit` | exit 0 |
| Next.js build | `next build` | 成功 |

## 13. Git 提交

| 用途 | SHA |
| --- | --- |
| 功能提交 `feat(subcontract): convert paid payments to cost drafts` | `65c0d37cabd08b95d6470ac3726a546d63c38aac` |
| FIX-01 功能修复 `fix(subcontract): detect contract and party source changes` | `95d74f80ad13ccf68c2732355fb6ee9742df2123` |
| FIX-02 功能修复 `fix(subcontract): read conversion sources from consistent snapshot` | `110a73d931e3f95552344b7c616717621abab2ae` |
| 基线 | `c5a3c847dfc304147879fc8d3a50d88812455a6e` |

## 14. CI

| 流水线 | Run ID | headSha | Job | 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | 52075284740 | `65c0d37` | api-test / worker-test / compose-validate | success |
| frontend-ci | 52075284776 | `65c0d37` | web-check | success |
| backend-ci | 52079623046 | `95d74f8` | api-test | success |
| backend-ci | 52079623046 | `95d74f8` | worker-test | success |
| backend-ci | 52079623046 | `95d74f8` | compose-validate | success |
| backend-ci | 52085528763 | `110a73d` | api-test | success |
| backend-ci | 52085528763 | `110a73d` | worker-test | success |
| backend-ci | 52085528763 | `110a73d` | compose-validate | success |

FIX-01、FIX-02 均未改动前端，`frontend.yml` 仅以 `apps/web/**`、`pnpm-lock.yaml`、`pnpm-workspace.yaml`
与自身工作流为触发路径，因此 `95d74f8`、`110a73d` 不触发 frontend-ci 属于预期；最近一次前端 CI
（`52075284776`，`65c0d37`）的 web-check 为 success，前端代码自那以后无改动。

## 15. 内存数据限制与治理边界

- 仅使用现有 `InMemorySubcontractCostConversionRepository`，数据保存在进程内存，**服务重启即丢失**；
- FIX-02 未新增表结构、ORM 或事务，来源快照读取仅依赖分包仓储现有的进程内锁；
- 未连接业务 PostgreSQL，未新增 ORM、Alembic migration、数据库表、索引、触发器、RLS，
  未执行 DDL/DML/upgrade/downgrade；
- 未改变 B1/B2/B3 授权状态；未改变分包付款状态机；未修改劳务工资转成本模块；
- 未改变现有 WBS 分摊及实际成本统计规则；
- 未自动确认成本支出、未生成真实银行支付或到账凭证；
- 跨仓储写入以**补偿回滚**保证不留孤立成本记录，并有故障注入测试证明，未宣称数据库事务原子性。

## 16. 未完成项与真实限制

1. 转换关联记录与成本支出跨两个仓储，回滚为补偿删除而非数据库事务；若补偿本身失败（如进程崩溃）
   仍可能残留草稿支出，需要后续持久化层用真实事务解决。
2. 内存仓储无法验证多进程/多实例并发，本轮并发证明仅覆盖单进程多线程。
   FIX-02 的一致快照锁同样是进程内 `RLock`，**不宣称解决多实例并发**。
3. 来源变更只做**检测与提示**，不做自动更正；差异须由用户通过成本模块既有更正流程处理。
4. 预览按付款台账全量计算后排序，未做服务端分页（当前项目付款量级下可接受）。
