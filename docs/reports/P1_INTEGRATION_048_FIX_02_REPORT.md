# P1-INTEGRATION-048-FIX-02：修复后端日期依赖测试并恢复 CI 全绿

- 基线：main `eef13f018037447efec81266f5fe9f150f775c3e`
- 功能提交：`6f1ff74 test: stabilize date-dependent document and labor tests`
- 报告提交：本文件所在提交（`docs(reports): add P1-INTEGRATION-048-FIX-02 delivery report`）
- 性质：测试稳定性修复，不改变业务功能、业务规则和历史已验收模块。

---

## 一、两项失败的真实根因

### 1. `tests/test_document.py::test_borrow_overdue_flag`

- 测试硬编码 `planned_return_date="2026-12-31"`。
- `app/modules/document.py` 中 `create_borrow` 校验：`if data.planned_return_date < today: raise BusinessRuleError("计划归还日期不能早于今天")`，`today = self._today() = self._clock().date()`，默认 `clock = _now` → `datetime.now(UTC)`。
- 当前运行日期为 2027-01-01 后，`2026-12-31 < 2027-01-01`，触发 422，测试失败（`assert 422 == 201`）。
- 这是测试对真实运行日期的硬编码依赖，不是生产逻辑缺陷。

### 2. `tests/test_labor.py::test_leave_approval_and_statistics`

- 测试用 `_days(-2)` / `_days(-1)`（基于真实今天）构造请假起止日期，统计查询用 `_month()`（当前月）。
- `app/modules/labor.py` 的 `statistics` 按月份过滤已审批请假：`leave.start_date.strftime("%Y-%m") <= target <= leave.end_date.strftime("%Y-%m")`。
- 当真实今天为月初（2027-01-01）时，`_days(-2)`/`_days(-1)` 落在 2026-12，而 `_month()` 为 `2027-01`，请假记录不满足月份过滤，`leave_count` 为 0，出现 `assert 0 == 2`。
- 根因是测试日期构造与统计月份对真实日期的依赖；生产统计逻辑本身正确（审批后应按月份统计）。

---

## 二、修改文件与具体修复方式

| 文件 | 变更 | 修复方式 |
| --- | --- | --- |
| `apps/api/tests/test_document.py` | +9 | 测试 `client` fixture 构造 `InMemoryDocumentRepository` 时注入固定时钟 `clock=_frozen_now`（`_FROZEN_DATE = datetime(2026, 6, 30, tzinfo=UTC)`），使资料模块的“今天”固定；原 `planned_return_date="2026-12-31"` 在该时钟下合法且不逾期，保留原有 `overdue is False` 断言。 |
| `apps/api/tests/test_labor.py` | +21/-6 | 在 `test_leave_approval_and_statistics` 中使用 `monkeypatch` 冻结 `app.modules.labor._today` / `_now` 为固定日期 `2026-06-30`，并将该测试的请假日期固定为 `2026-06-28`/`2026-06-29`、统计月份固定为 `2026-06`，使请假日期与统计月份一致；保留原有审批、统计、重复审批拦截等全部断言。 |

说明：
- 两处修复均在测试层完成，未修改生产业务代码。
- `test_document.py` 的 `test_warnings_overdue_borrow` 等既有测试自行覆盖仓储时钟，不受影响。
- `monkeypatch` 在测试结束后自动恢复，不污染其他测试。

---

## 三、修复前后测试结果

### 修复前（基线 `eef13f0` 对应状态）

- `tests/test_document.py::test_borrow_overdue_flag`：FAILED（422 != 201）
- `tests/test_labor.py::test_leave_approval_and_statistics`：FAILED（`assert 0 == 2`）

### 修复后

- `tests/test_document.py`：`48 passed`
- `tests/test_labor.py`：`32 passed`
- 两个目标测试连续执行两次：

```
=== RUN 1 ===
2 passed
=== RUN 2 ===
2 passed
```

---

## 四、后端全量测试结果

```
1572 passed, 1 deselected
```

（排除 `tests/test_b1_database.py`、`tests/test_infra_connections.py` 与 `tests/test_health.py::test_readiness_checks_real_dependencies`，与既有测试约定一致。）

---

## 五、Ruff、Mypy 结果

- `ruff check app tests`：`All checks passed!`
- `ruff format --check tests/test_document.py tests/test_labor.py`：`tests/test_labor.py` 已格式化；`tests/test_document.py` 仅剩 1130/1177 行两处既有未格式化函数签名（与本次改动无关，本次改动区域已符合格式）。
- `mypy app`：`Success: no issues found in 76 source files`

---

## 六、CI 运行编号与 Job 结果

功能提交 `6f1ff74`：

| Run | Workflow | 结论 | Job |
| --- | --- | --- | --- |
| 53144409998 | backend-ci | success | api-test: success、compose-validate: success、worker-test: success |

- `frontend-ci` 触发路径为 `apps/web/**` 等，本次提交仅修改 `apps/api/tests/` 下两个测试文件，未触发新的 frontend-ci run。
- 最近一次 frontend-ci 为 `53141575071`（`f8653f9`）：success（web-check: success），本次未引入前端变更。

---

## 七、生产业务代码与边界

- 未修改任何生产业务代码（仅改 `apps/api/tests/test_document.py`、`apps/api/tests/test_labor.py`）。
- 未修改 P1-INTEGRATION-048 的成本计算、筛选、分页实现。
- 未修改 045、046、047 已验收功能。
- 未连接业务 PostgreSQL，未执行 DDL/DML/migration/upgrade/downgrade。
- 未新增 ORM、数据库表、索引、RLS，未改变 B1/B2/B3 授权状态。
