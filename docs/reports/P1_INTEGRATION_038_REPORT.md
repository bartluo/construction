# P1-INTEGRATION-038 交付报告：施工计划任务与安全检查、隐患整改证据联动

## 一、任务概述

在既有接口 `GET /api/v1/projects/{project_id}/schedule/plans/{plan_id}/tasks/{task_id}/execution-evidence` 中新增"安全检查与隐患整改证据"分区，使施工计划任务可以按显式 WBS 关联追溯安全检查记录、安全隐患、整改与复查记录。

本轮为只读证据联动，不新增/修改 ORM、数据库表、索引、触发器、RLS 或 Alembic migration，继续使用 InMemory Repository 与既有只读 lookup 模式。

## 二、实际修改文件

| 文件 | 修改内容 |
| --- | --- |
| `apps/api/app/modules/safety.py` | 新增 `list_raw_inspections(project_id)` 只读快照（Protocol 与实现），不触发逾期同步、不修改检查记录 |
| `apps/api/app/modules/schedule.py` | 新增 `SafetyEvidenceInspection`、`SafetyEvidenceRectification`、`SafetyEvidenceReview`、`SafetyEvidenceIssue`、`SafetyEvidence` 模型与 `SafetyEvidenceLookup`；`InMemoryScheduleRepository` 新增 `safety_lookup` 注入；新增 `_safety_evidence()` 分区；`ExecutionEvidence` 新增 13 个 `safety_*` 字段 |
| `apps/api/app/main.py` | 新增 `_safety_evidence(project_id, wbs_task_id)` 只读闭包并装配到计划仓储；导入新增证据模型 |
| `apps/api/tests/test_schedule.py` | 新增 18 项 P1-INTEGRATION-038 后端专项测试 |
| `apps/web/src/lib/api-client.ts` | 新增 `ScheduleExecutionEvidenceSafetyInspection/Rectification/Review/Issue` 类型，`ScheduleExecutionEvidence` 增加 `safety_*` 字段 |
| `apps/web/src/app/(app)/schedule/sections-execution.tsx` | 新增 `SafetyEvidenceSection` 分区并接入执行证据面板 |
| `apps/web/tests/components/schedule-workspace.test.tsx` | 执行证据夹具补默认 `safety_*` 字段；新增 15 项 P1-INTEGRATION-038 前端专项测试 |
| `docs/reports/P1_INTEGRATION_038_REPORT.md` | 本报告 |

## 三、真实数据模型与关联链

### 3.1 复用既有显式关联（未新增字段）

检查现有实现后发现安全模块**已有可靠的显式 WBS 关联字段**，因此按任务要求直接复用，不重复增加字段：

| 模型 | 位置 | WBS 字段 | 关键字段 |
| --- | --- | --- | --- |
| `Inspection` | `apps/api/app/modules/safety.py` | `wbs_task_id: str \| None` | `code`、`title`、`type`、`area`、`location`、`inspector`、`inspected_at`、`items[]`、`result`、`description`、`issue_count`、`site_log_id`、`hazard_id` |
| `SafetyIssue` | 同上 | `wbs_task_id: str \| None` | `code`、`title`、`type`、`severity`、`description`、`location`、`responsible_unit`、`responsible_person`、`rectification_deadline`、`discovered_at`、`status`、`inspection_id`、`hazard_id`、`closed_at` |
| `Rectification` | 同上 | 经 `issue_id` 归属 | `code`、`responsible_unit`、`responsible_person`、`requirement`、`measures`、`deadline`、`status`、`completed_at`、`completion_description`、`completion_result`、`returned_count`、`return_reason` |
| `Review` | 同上 | 经 `issue_id` / `rectification_id` 归属 | `code`、`reviewer`、`reviewed_at`、`result`、`opinion` |

关联链：`ScheduleTask.wbs_task_id == Inspection.wbs_task_id`、`ScheduleTask.wbs_task_id == SafetyIssue.wbs_task_id`；`Rectification` 与 `Review` 通过 `issue_id` 归到对应隐患下，逐条展示，不合并。

真实枚举：`InspectionType` = daily / special / comprehensive / pre_holiday / resume；检查结论 `result` = qualified / unqualified；`IssueSeverity` = minor / major / critical；`IssueStatus` = pending_rectification / rectifying / pending_review / closed / escalated；`RectificationStatus` = pending / processing / submitted / returned / overdue / passed / failed；`ReviewResult` = passed / failed。

### 3.2 证据字段

- 安全检查：记录 ID、编号、标题、检查类型、检查区域、检查地点、检查人员、检查时间、检查内容（描述 + 各检查项结果）、检查项数、不合格项数、检查结论、关联隐患数、来源 `site_log_id` / `hazard_id`。
- 隐患：ID、编号、标题、类型、描述、风险等级、地点、状态、责任单位、责任人、整改期限、发现日期、来源安全检查编号、`closed_at`、`closed_by_review`。
- 整改：ID、编号、责任单位、责任人、整改要求、整改措施、整改期限、整改状态、完成时间、完成说明与结果、退回次数与原因。
- 复查：ID、编号、所属整改、复查人、复查日期、复查结果、复查意见。

## 四、WBS 关联校验与锁外调用方式

- 写入校验沿用安全模块既有 `_require_wbs()`：`create_inspection`、`update_hazard`、`create_hazard` 在进入仓储锁**之前**调用；`_create_issue_locked` 由 `convert_inspection` 在锁内调用（既有实现，本轮未改动）。
- 校验通过 `wbs_lookup`（装配为 `app.state.task_repository.get`）判定任务存在与项目归属；任务不存在或不属于当前项目时抛出 `NotFoundError`，API 统一返回 **404**（既有安全模块约定，见 `tests/test_safety.py`）。写入失败不产生部分记录，测试已用查询快照比对验证。
- 证据查询侧：`InMemoryScheduleRepository.execution_evidence()` 仅在计划锁内读取计划与任务快照，释放锁后再调用 `self._safety_lookup(project_id, wbs_task_id)`；`_safety_evidence` 闭包只读取安全仓储 `list_raw_inspections` / `list_raw_issues` / `list_raw_rectifications` / `list_raw_reviews` 快照，不回调计划或 WBS 写路径，避免锁嵌套。

## 五、项目与任务隔离方式

1. `execution_evidence()` 通过 `_require_plan` / `_require_task` 校验 `project_id`、`plan_id`、`task_id` 真实归属，跨项目或不存在的计划/任务直接拒绝。
2. 闭包内对每条记录再次断言 `record.project_id == project_id`，并按 `wbs_task_id` 与当前任务精确匹配；不同项目、同一项目不同 WBS 任务的记录互不串扰。
3. 未关联 WBS（`wbs_task_id is None`）的检查/隐患不归入任何任务；不按检查名称、隐患描述、责任班组、区域或施工日志内容推断归属。
4. 同一检查、同一隐患涉及多个任务时，按真实显式关联逐条展示；多条检查、多个隐患、多个整改和复查记录分别保留，不合并。
5. 状态语义严格区分：
   - 检查结论合格 ≠ 隐患已整改；
   - 整改状态 `submitted`（已提交待复查）≠ 复查通过；
   - `closed_by_review` 仅在存在 `result == "passed"` 的复查记录时为 `true`；隐患状态为 `closed` 但无复查通过记录时前端显示"隐患已关闭（未找到复查通过记录）"而非闭环。
6. 异常表达区分：查询能力未接入 → "查询能力未接入"；任务未关联 WBS → "计划任务未关联 WBS 任务"；无记录 → "未找到关联 WBS 任务 … ；缺少记录不代表该任务安全合格"；查询异常 → lookup 直接抛异常，不伪装为空记录或检查通过。

## 六、前端展示

`SafetyEvidenceSection` 位于执行证据面板既有分区之后（施工日志 → 进度历史 → 试验检测 → 材料消耗 → 设备投入 → 劳务投入 → 安全检查与隐患整改），包含：

- 指标：安全检查记录数、不合格检查数、隐患数、未闭环隐患数、整改任务数、已提交待复查数、复查数、复查通过数；
- 安全检查摘要：编号、日期、类型、标题、检查人员、区域、地点、检查内容、检查项/不合格项、原始检查结论与记录状态、来源记录 ID；
- 安全隐患清单：编号、标题、等级、类型、描述、地点、发现日期、整改期限、责任单位与责任人、整改状态、闭环状态、来源记录 ID 与来源安全检查编号；
- 每个隐患下分别展示整改记录与复查记录（含来源 ID、完成时间、退回原因、复查意见）；
- 空状态（暂无检查 / 暂无隐患）、未关联提示、失败提示与"重试查询现场执行证据"入口。

既有异步隔离机制（请求序号 + 项目/计划/任务键比对）保证项目、计划、任务切换时清空旧安全证据，迟到响应不覆盖当前界面。

## 七、只读边界落实

- 不自动创建检查/隐患/整改/复查记录，不改变检查结论或隐患状态，不生成整改验收结论；
- 不修改 WBS 进度、施工计划实际进度，不把记录数量转换为安全评分或风险等级，不以缺少记录作为安全合格依据；
- 专项测试 `test_execution_evidence_safety_read_only` 比对查询前后的检查、隐患、整改、复查全量快照完全一致，并确认隐患仍处于 `pending_review`（未被查询自动关闭）。

## 八、测试结果

### 8.1 后端专项（`tests/test_schedule.py -k safety`）

`18 passed, 145 deselected`。覆盖：

1. 安全检查显式 WBS 关联正常展示（`..._safety_inspection_explicit_link`）
2. 隐患显式 WBS 关联正常展示（`..._safety_issue_explicit_link`）
3. 同一任务多条安全检查记录（`..._safety_multi_inspections`）
4. 同一任务多个隐患记录（`..._safety_multi_issues`）
5. 整改与复查状态分别展示（`..._safety_rectification_and_review_separate`）
6. 复查未通过不闭环（`..._safety_failed_review_not_closed`）
7. 不同 WBS 任务隔离（`..._safety_wbs_isolation`）
8. 不同项目隔离（`..._safety_project_isolation`）
9. 不存在的 WBS 任务拒绝关联（`test_safety_inspection_reject_missing_wbs`、`test_safety_issue_reject_missing_wbs`）
10. 跨项目 WBS 任务拒绝关联（`test_safety_records_reject_cross_project_wbs`）
11. 旧记录未填 WBS 兼容（`..._safety_legacy_without_wbs`）
12. 未关联记录不被错误归属（`..._safety_unlinked_not_attributed`）
13. 查询异常不伪装为空（`..._safety_lookup_failure_not_faked`）
14. 能力未接入明确表达（`..._safety_capability_missing`）
15. 未整改隐患不显示为闭环（`..._safety_open_issue_not_closed`）
16. 只读查询不修改安全记录（`..._safety_read_only`）
17. 真实 TestClient 校验最终 JSON（`..._safety_json_response`）
18. 既有安全模块回归（`tests/test_safety.py` 27 passed）

### 8.2 后端全量

`pytest`：**1372 passed**（基线 1354，本轮 +18），耗时 327.56s。

### 8.3 前端专项（`schedule-workspace.test.tsx -t "P1-INTEGRATION-038"`）

`15 passed, 103 skipped`。覆盖：正常展示、多条检查、多个隐患、整改中未闭环、待复查未闭环、复查通过、复查未通过、空状态、未关联状态、查询失败与重试、项目切换清空、计划切换清空、任务切换清空、迟到响应隔离、032—037 既有分区无回归。

### 8.4 前端全量

`vitest run`：**43 files / 724 tests passed**（基线 709，本轮 +15）。

### 8.5 静态检查与构建

| 检查 | 结果 |
| --- | --- |
| `ruff check app tests` | All checks passed |
| `mypy app` | Success: no issues found in 72 source files |
| `eslint .` | 退出码 0 |
| `tsc --noEmit` | 退出码 0 |
| `next build` | 构建成功 |

## 九、CI 结果

功能提交 `896db7d`：

| Workflow | Run ID | Attempt | 结论 | Job 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | [51898230071](https://github.com/bartluo/construction/actions/runs/51898230071) | 1 | success | api-test success（Ruff lint / Mypy type check / Pytest）/ worker-test success（Ruff lint / Pytest worker）/ compose-validate success |
| frontend-ci | [51898230142](https://github.com/bartluo/construction/actions/runs/51898230142) | 1 | success | web-check success（ESLint / TypeScript type check / Vitest / Next.js production build） |

## 十、未覆盖事项与真实限制

1. **未新增数据库持久化**：全部为 InMemory Repository，进程重启数据丢失；本轮无 ORM、业务表、索引、触发器、RLS 或 Alembic migration 变更，未执行 upgrade/downgrade，未连接任何业务数据库。
2. **写入层校验返回码为 404**：WBS 关联校验经 `task_repository.get` 抛出 `NotFoundError`，API 返回 404（既有安全模块约定），不是 422；本轮测试按真实行为断言。
3. **`update_issue` 无 WBS 字段**：`IssuePatch` 不包含 `wbs_task_id`，隐患的 WBS 关联只能在登记（`POST /issues`）或由检查转隐患（`POST /inspections/{id}/issues`）时确定；本轮未扩展该写入面。
4. **检查转隐患沿用检查归属**：`convert_inspection` 在未显式传入 `wbs_task_id` 时继承检查记录的 `wbs_task_id`，属既有业务行为，本轮未改动。
5. **整改/复查无独立 WBS 字段**：整改与复查通过 `issue_id` 归属到隐患，不单独关联 WBS；这是既有模型的真实结构。
6. **未建立安全评分/风险等级转换**：按边界要求，未将记录数量转换为安全评分或风险等级，也未提供任何"安全合格"判定。
7. **前端仅覆盖组件级测试**：未做 E2E 浏览器测试，未验证真实后端联调下的分页或大数据量渲染表现。
8. ~~**未修改的安全写路径**：`_create_issue_locked` 中的 `_require_wbs` 仍在仓储锁内调用~~ —— 已由 FIX-01 修复，见第十二节。

## 十一、数据库与授权边界

- 继续使用 InMemory Repository 与既有只读 lookup 模式；
- 未新增或修改 ORM、数据库业务表、索引、触发器、RLS；
- 未新增 Alembic migration，未执行 `alembic upgrade` / `downgrade`；
- 未连接未经授权的业务数据库；本文所列测试均为 CI 临时进程内测试，不代表生产数据库验证；
- 未改变任何既有治理状态或历史数据库处置决定。

---

# 附录：P1-INTEGRATION-038-FIX-01 修复记录

## 一、修复目标

修复 `SafetyRepository.convert_inspection() → _create_issue_locked() → _require_wbs()` 在仓储锁内执行 WBS lookup 的锁边界问题，将 WBS 存在性与项目归属校验移到进入仓储锁之前。

## 二、实际修改文件

| 文件 | 修改内容 |
| --- | --- |
| `apps/api/app/modules/safety.py` | 新增 `_resolve_wbs()`（锁外 WBS 校验并返回已校验结果）；`convert_inspection()` 改为两阶段；`_create_issue_locked()` 移除 `_require_wbs` 并增加 `wbs_checked` 强制参数；`create_issue()` 改为锁外校验后写入 |
| `apps/api/tests/test_safety_fix_038.py` | 新增 12 项 FIX-01 专项测试（含锁探针与并发） |

038 只读证据查询（`_safety_evidence`、`SafetyEvidence*` 模型、前端分区）未改动。

## 三、锁外校验证据

`convert_inspection()` 现为两阶段：

```text
第一阶段（锁外）
  with self._lock: snapshot = self._inspection_or_404(project_id, inspection_id)
  wbs_task_id = self._resolve_wbs(project_id, data.wbs_task_id or snapshot.wbs_task_id)
      └─ 锁外调用 wbs_lookup，任务不存在/不属于当前项目时报错

第二阶段（锁内，原子写入）
  重新读取 inspection 并复检：记录仍存在、仍属当前项目、仍有不合格项、
  危险源引用有效、检查记录的 WBS 关联未被改写（否则 ConflictError）
  逐项调用 _create_issue_locked(..., wbs_checked=True)
```

- `_create_issue_locked()` 不再执行任何外部 WBS lookup；`wbs_checked` 必须由 `_resolve_wbs` 的成功路径传入，否则抛 `BusinessRuleError("WBS 关联校验必须在仓储锁外完成")`，防止调用方伪造已校验状态。
- `create_issue()` 同样在锁外调用 `_resolve_wbs`，锁内写入。

**可验证的锁探针**：`_LockProbeRepository` 在 WBS lookup 回调内由独立线程以非阻塞方式尝试获取仓储锁（详见 FIX-02 附录；FIX-01 初版的同线程探针因 RLock 可重入而无效，已修正）。锁内执行时独立线程获取失败，判定为持锁；锁外执行时独立线程立即可得锁。测试 `test_convert_wbs_lookup_runs_outside_lock`、`test_create_issue_wbs_lookup_runs_outside_lock`、`test_convert_concurrent_no_duplicate_issues` 断言 `calls` 中全部 `in_lock is False`。

## 四、并发与失败回滚

| 场景 | 结果 |
| --- | --- |
| 并发重复转换（6 线程，同一幂等键） | 隐患数等于不合格项数（不重复），全部 lookup 锁外执行 |
| 锁外校验后检查记录 WBS 被改写 | 抛 `ConflictError`，不产生隐患，不静默使用旧结果 |
| WBS lookup 抛异常 | 异常直接上抛，隐患数为 0，检查记录 `issue_count` 不变 |
| 危险源引用无效（多检查项） | `BusinessRuleError`，隐患数为 0，`issue_count` 不变 |
| 锁内绕过校验直接调用 `_create_issue_locked` | 抛 `BusinessRuleError`，无写入 |

检查记录、项目归属、重复转换、幂等与状态事件语义保持不变（`StatusEvent(action="register", to_status="pending_rectification")`）。

## 五、测试结果

- FIX-01 专项：`tests/test_safety_fix_038.py` **12 passed**
- 安全模块专项：`tests/test_safety.py` **27 passed**（与 FIX-01 合计 39 passed）
- 后端全量：`pytest` **1384 passed**（FIX 前 1372，本轮 +12）
- `ruff check app tests`：All checks passed
- `mypy app`：Success: no issues found in 72 source files
- 本轮未改动前端，未重跑前端检查

专项覆盖：WBS lookup 锁外执行、不存在的 WBS 拒绝、跨项目 WBS 拒绝、lookup 异常不产生隐患、失败无部分写入、并发不重复、原流程兼容（真实 TestClient）、转换隐患保留原检查 WBS 关联、旧检查无 WBS 兼容、锁内拒绝未校验写入。

## 六、CI 结果

修复提交 `a3d8496`：

| Workflow | Run ID | Attempt | 结论 | Job 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | [51965916950](https://github.com/bartluo/construction/actions/runs/51965916950) | 1 | success | api-test success（Ruff lint / Mypy type check / Pytest）/ worker-test success / compose-validate success |

本轮仅修改后端文件，未触发 frontend-ci。

## 七、边界确认

- 未新增数据库表、ORM、migration、索引、触发器或 RLS，未连接业务数据库；
- 未改变安全检查、隐患、整改与复查的业务状态语义；
- 未修改 038 只读证据查询功能；
- 未重构无关安全模块。

---

# 附录：P1-INTEGRATION-038-FIX-02 锁探针修正

## 一、修正原因

FIX-01 的 `_LockProbeRepository._probe_lookup()` 在 WBS lookup 回调中由当前线程调用 `self._lock.acquire(blocking=False)`。仓储使用 `threading.RLock`，同线程可重入获取，因此该探针在锁内、锁外都能成功获取锁，无法证明 lookup 是否在锁外执行。

## 二、探针实现

修改文件：`apps/api/tests/test_safety_fix_038.py`（仅测试文件，业务实现未改动）。

- 新增 `probe_lock_from_other_thread()`：启动独立线程 `safety-lock-probe`，在该线程内用 `self._lock.acquire(blocking=False)` 非阻塞尝试获取仓储锁，取得后立即释放；`join(timeout=5)` 并断言线程已结束。返回 `True` 表示锁被占用（lookup 在锁内）。
- `_probe_lookup()` 改为调用该独立线程探针，并将真实结果记入 `calls`（`(project_id, task_id, in_lock)`）。
- 探针只读：不写入任何仓储数据，也不改变 lookup 的返回值语义。
- 探针为同步等待（`join`），lookup 期间持有当前线程，保证判定与 lookup 时刻一致。

## 三、探针自检结果

| 自检用例 | 断言 | 结果 |
| --- | --- | --- |
| `test_probe_detects_lock_held_inside_repository_lock` | 锁外探针返回 `False`；`with repo._lock:` 内探针返回 `True`；退出锁后恢复 `False` | passed |
| `test_probe_flags_lookup_inside_lock` | 人为在 `with repo._lock:` 内调用 `_probe_lookup`，记录为 `("p1", "wbs-1", True)` | passed |

自检证明：探针能识别锁被占用（旧探针在同线程 RLock 重入下会错误返回“锁外”），因此锁外断言具有实际验证能力。

## 四、专项与全量测试结果

- FIX-02 专项：`tests/test_safety_fix_038.py` **14 passed**（12 项 FIX-01 用例 + 2 项探针自检）
- 安全模块回归：`tests/test_safety.py` **27 passed**（与 FIX-02 合计 41 passed）
- 后端全量：`pytest` **1386 passed**（FIX-01 后 1384，本轮 +2 自检）
- `ruff check app tests`：All checks passed
- `mypy app`：Success: no issues found in 72 source files
- 未改动前端，未重跑前端检查

覆盖的锁外/边界场景：`convert_inspection` 锁外 lookup、`create_issue` 锁外 lookup、不存在的 WBS 拒绝转换、跨项目 WBS 拒绝转换、lookup 异常不产生隐患、多检查项失败无部分写入、并发重复转换不重复、两阶段之间检查记录 WBS 变更时拒绝写入（`ConflictError`）、旧检查无 WBS 兼容、真实 TestClient 转换流程兼容。

## 五、CI 结果

测试提交 `4ee1039`：

| Workflow | Run ID | Attempt | 结论 | Job 结果 |
| --- | --- | --- | --- | --- |
| backend-ci | [51967644221](https://github.com/bartluo/construction/actions/runs/51967644221) | 1 | success | api-test success（Ruff lint / Mypy type check / Pytest）/ worker-test success / compose-validate success |

本轮仅修改后端测试文件，未触发 frontend-ci。

## 六、边界确认

- 未改变 FIX-01 的两阶段转换流程、WBS 项目归属校验、幂等、状态事件与隐患生成逻辑；
- 未新增数据库表、ORM、migration、索引、触发器或 RLS，未连接业务数据库；
- 未修改 P1-INTEGRATION-038 前端只读证据功能；
- 未删除或放宽任何既有断言，未跳过任何测试。


