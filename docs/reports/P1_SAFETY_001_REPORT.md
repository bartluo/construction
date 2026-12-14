# P1-SAFETY-001 施工安全管理模块 — 交付报告

## 1. 基本信息

| 项目 | 内容 |
| --- | --- |
| 任务编号 | P1-SAFETY-001 |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | `main` |
| 基线 SHA | `46d74b881772b83e0823e9c1207807bc3c803728` |
| 功能提交 SHA | `bfc27cc9f6efd3f12470a47631aa29b725d32a58` |
| 最终 HEAD | `bfc27cc9f6efd3f12470a47631aa29b725d32a58`（本报告随同文档提交后 HEAD 前移，功能代码 SHA 不变） |
| 提交说明 | `feat(safety): 新增施工安全管理模块（风险、隐患、整改、复查、方案、监测、培训、演练、事件、档案与统计）` |

## 2. 变更文件

后端：

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/safety.py` | 新增（3534 行） | 领域模型、状态机、`SafetyRepository` Protocol、`InMemorySafetyRepository` |
| `apps/api/app/api/safety.py` | 新增（876 行） | 63 个 REST 路由，统一响应/异常，权限码描述 |
| `apps/api/tests/test_safety.py` | 新增（1047 行） | 27 项安全专项测试 |
| `apps/api/app/main.py` | 修改（+7 行） | 注册 `InMemorySafetyRepository` 与 safety 路由 |

前端：

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/safety/page.tsx` | 新增 | 页面入口 + `PermissionGate` |
| `apps/web/src/app/(app)/safety/safety-workspace.tsx` | 新增 | 主工作区：项目切换、并发加载、防重复提交、15 分区切换 |
| `apps/web/src/app/(app)/safety/types.tsx` | 新增 | 共享类型、分区定义、状态标签映射、通用展示组件 |
| `apps/web/src/app/(app)/safety/overview-sections.tsx` | 新增 | 安全总览、安全统计、安全档案 |
| `apps/web/src/app/(app)/safety/risks-hazards-sections.tsx` | 新增 | 安全风险辨识、危险源台账 |
| `apps/web/src/app/(app)/safety/inspections-issues-sections.tsx` | 新增 | 安全检查、安全隐患、整改通知、整改处理、复查验收 |
| `apps/web/src/app/(app)/safety/schemes-monitoring-others-sections.tsx` | 新增 | 专项施工方案、危大工程监测、教育培训、应急演练、安全事件 |
| `apps/web/src/lib/api-client.ts` | 修改（+1379 行） | safety 段 API 类型与请求函数 |
| `apps/web/src/lib/permissions/codes.ts` | 修改（+41 行） | 39 个 `safety:*` 权限码 |
| `apps/web/src/lib/navigation/menu.ts` | 修改（+6 行） | 侧边菜单「安全管理」入口 |
| `apps/web/tests/components/safety-workspace.test.tsx` | 新增（825 行） | 18 项前端测试 |

合计 15 个文件、新增 12691 行、删除 0 行（未删除或回滚任何历史代码与迁移）。

## 3. 功能完成情况

目标闭环「风险辨识 → 危险源台账 → 安全检查 → 安全隐患 → 整改通知 → 整改处理 → 复查验收 → 安全档案 → 安全统计」已全部打通，前端 15 个分区均调用真实 API。

| 编号 | 功能 | 状态 | 实现要点 |
| --- | --- | --- | --- |
| ① | 安全总览 | 完成 | `GET /overview` 由后端计算风险、隐患、整改、复查、方案、监测、培训、演练、事件等指标；前端只渲染 |
| ② | 安全风险辨识 | 完成 | 等级 = 可能性×影响，≤4 低 / ≤9 中 / ≤15 高 / >15 重大（`risk_level_of`）；支持登记即评估、复评、解除；`GET /risks/{id}/history` 返回评估与等级调整合并历史 |
| ③ | 危险源台账 | 完成 | 登记/编辑/查询/状态变更；状态机 active↔suspended→disabled；追加式管控记录与状态历史；停用后不可恢复 |
| ④ | 安全检查 | 完成 | 日常/专项/综合/节前/复工五类；逐项记录合格/不合格/不适用；提交后结果不可覆盖；不合格项可转隐患；检查计划台账 |
| ⑤ | 安全隐患 | 完成 | 后端自动编号 `SIS-YYYYMMDD-NNNN`；状态 pending_rectification/rectifying/pending_review/closed/escalated；升级需原因；已关闭禁止删除；`GET /issues/{id}/timeline` 完整时间线 |
| ⑥ | 整改通知与处理 | 完成 | 同一隐患存在活动整改任务时拒绝重复生成（409）；提交完成申请、退回（追加记录）、逾期标记（`/rectifications/mark-overdue`）；事件只追加不覆盖 |
| ⑦ | 复查验收 | 完成 | 仅「已提交整改」的隐患可复查；通过关闭隐患、不通过退回整改；无整改记录时不允许复查，不能绕过整改关闭隐患 |
| ⑧ | 专项施工方案台账 | 完成 | 内部状态机 draft→pending_review→review_passed/review_returned→archived；版本追加式管理；界面明示内部审查≠法定审批/专家论证/主管部门审查 |
| ⑨ | 危大工程监测 | 完成 | 预警/报警阈值由项目输入参数确定，不做任何法规阈值假设；读数按阈值判定 normal/warning/alarm；界面明示不替代专业监测单位 |
| ⑩ | 安全教育培训 | 完成 | 培训类型、参训人员逐人结果（合格/不合格/缺席）、人数与合格率由后端统计 |
| ⑪ | 应急演练 | 完成 | planned→in_progress→completed/cancelled 状态机；过程记录追加；跟踪状态更新 |
| ⑫ | 安全事件 | 完成 | reported→investigating→rectifying→closed 状态机；处理记录追加；界面明示不替代法定事故上报 |
| ⑬ | 安全档案与统计 | 完成 | `GET /statistics` 按风险等级/区域/责任单位/危险源/培训类型/月度趋势/监测预警等维度后端计算；`GET /archive` 汇总跨业务单据 |

## 4. API 清单

前缀：`/api/v1/projects/{project_id}/safety`，共 63 个路由（从应用 OpenAPI schema 实际导出，非手工推测）。

| 资源 | 路由 |
| --- | --- |
| 总览/统计/档案 | `GET /overview`、`GET /statistics`、`GET /archive` |
| 安全风险 | `GET /risks`、`POST /risks`、`GET /risks/{risk_id}`、`PATCH /risks/{risk_id}`、`POST /risks/{risk_id}/assess`、`POST /risks/{risk_id}/release`、`GET /risks/{risk_id}/history` |
| 危险源 | `GET /hazards`、`POST /hazards`、`GET /hazards/{hazard_id}`、`PATCH /hazards/{hazard_id}`、`POST /hazards/{hazard_id}/status`、`POST /hazards/{hazard_id}/control-records` |
| 安全检查 | `GET /inspections`、`POST /inspections`、`GET /inspections/{inspection_id}`、`PATCH /inspections/{inspection_id}`、`POST /inspections/{inspection_id}/issues`、`GET /inspection-plans`、`POST /inspection-plans` |
| 安全隐患 | `GET /issues`、`POST /issues`、`GET /issues/{issue_id}`、`PATCH /issues/{issue_id}`、`DELETE /issues/{issue_id}`、`POST /issues/{issue_id}/escalate`、`GET /issues/{issue_id}/timeline` |
| 整改 | `POST /issues/{issue_id}/rectifications`、`GET /rectifications`、`GET /rectifications/{rectification_id}`、`POST /rectifications/{rectification_id}/submit`、`POST /rectifications/{rectification_id}/return`、`POST /rectifications/mark-overdue` |
| 复查 | `POST /issues/{issue_id}/reviews`、`GET /reviews` |
| 专项施工方案 | `GET /schemes`、`POST /schemes`、`GET /schemes/{scheme_id}`、`POST /schemes/{scheme_id}/versions`、`POST /schemes/{scheme_id}/status` |
| 危大工程监测 | `GET /monitorings`、`POST /monitorings`、`GET /monitorings/{monitoring_id}`、`PATCH /monitorings/{monitoring_id}`、`POST /monitorings/{monitoring_id}/readings`、`POST /monitorings/{monitoring_id}/disposals`、`POST /monitorings/{monitoring_id}/stop` |
| 教育培训 | `GET /trainings`、`POST /trainings`、`GET /trainings/{training_id}` |
| 应急演练 | `GET /drills`、`POST /drills`、`GET /drills/{drill_id}`、`POST /drills/{drill_id}/status`、`POST /drills/{drill_id}/processes`、`POST /drills/{drill_id}/follow-up` |
| 安全事件 | `GET /events`、`POST /events`、`GET /events/{event_id}`、`POST /events/{event_id}/status` |

## 5. 页面清单

菜单「安全管理」→ `/safety`，权限 `safety:risk:read`，共 15 个分区。

| 分区 | 组件 |
| --- | --- |
| 安全总览 | `SafetyOverviewSection` |
| 安全风险辨识 | `SafetyRisksSection` |
| 危险源台账 | `SafetyHazardsSection` |
| 安全检查 | `SafetyInspectionsSection` |
| 安全隐患 | `SafetyIssuesSection` |
| 整改通知 | `SafetyRectificationNoticeSection` |
| 整改处理 | `SafetyRectificationHandlingSection` |
| 复查验收 | `SafetyReviewsSection` |
| 专项施工方案 | `SafetySchemesSection` |
| 危大工程监测 | `SafetyMonitoringsSection` |
| 安全教育培训 | `SafetyTrainingsSection` |
| 应急演练 | `SafetyDrillsSection` |
| 安全事件 | `SafetyEventsSection` |
| 安全统计 | `SafetyStatisticsSection` |
| 安全档案 | `SafetyArchiveSection` |

交互约束均已实现：项目下拉切换会清空数据并回到「安全总览」；加载/空/错误三态与「重试」按钮；表单必填校验；关键写操作二次确认（风险解除、危险源停用、隐患删除、方案状态变更、监测停止、演练状态变更、事件状态变更等）；`savingRef` 防重复提交；详情面板展示追加式事件历史；状态标签着色；页面顶部内存存储 `role="note"` 提示；不伪造身份、审批或授权信息。

## 6. Repository 实现与已知限制

- `SafetyRepository`：`Protocol`，定义全部读写方法。
- `InMemorySafetyRepository`：进程内存实现，单把 `RLock` 保护编号生成、状态流转与所有写入；`project_id` 隔离；编号 `PREFIX-YYYYMMDD-NNNN`（SRK/SHZ/SIN/SIS/SRC/SRV/SSP/SMN/STR/SDR/SEV），锁内自增保证并发唯一。
- 业务校验先于写入，校验失败不留下部分数据；状态事件与整改/复查/审查/处置历史只追加、不改写、不删除。
- 重要创建接口支持 `idempotency_key` 幂等键。
- 列表支持分页与筛选；统一响应 `result`/`paginate`；统一异常 `NotFoundError`→404、`BusinessRuleError`→422、`ConflictError`→409。
- 与 WBS 任务为只读关联：`main.py` 注入 `wbs_lookup=lambda project_id, task_id: app.state.task_repository.get(project_id, task_id)`，不修改上游记录；与物料、质量模块无写入耦合。
- 已知限制：数据仅存于进程内存，重启丢失；无附件对象存储（仅保存附件元数据）；无正式身份认证与审批授权；内部审查、监测预警、事件登记均不替代法定审批、专家论证、主管部门审查、专业监测或法定事故报告。

## 7. 测试命令与真实结果

后端（cwd `apps/api`，venv `apps/api/.venv`）：

```
python -m ruff check .            → All checks passed!
python -m mypy app                → Success: no issues found in 38 source files
python -m pytest --ignore=tests/test_b1_database.py -q
                                  → tests=245 failures=0 errors=0 skipped=0
```

其中安全专项 `apps/api/tests/test_safety.py` 共 27 项，覆盖风险等级规则、评估与等级历史、危险源状态机、检查提交后不可覆盖、检查转隐患、隐患编号与升级、关闭后不可删除、整改重复生成拒绝、退回与逾期、复查通过/不通过与绕过整改拦截、方案状态机与版本、监测阈值判定、培训统计、演练与事件状态机、项目隔离、并发编号唯一、幂等键、分页筛选、校验失败无部分写入。

前端（cwd `apps/web`）：

```
npx tsc --noEmit   → 通过（无输出）
npx eslint src tests → 通过（无输出）
npx vitest run     → Test Files 16 passed (16) / Tests 144 passed (144)
npx next build     → ✓ Compiled successfully，17 个静态页面，含 /safety 路由（23.5 kB）
```

`next build` 首次因 Windows 文件锁在清理 `.next` 缓存时返回 `EPERM`（环境问题，非代码问题），删除 `.next` 后重建成功。

## 8. GitHub Actions 真实结论

| Workflow | Run ID | 结论 |
| --- | --- | --- |
| backend-ci | 49314057787 | success |
| frontend-ci | 49314058172 | success |

各 Job 结论：

| Workflow | Job | 结论 |
| --- | --- | --- |
| backend-ci | api-test | success |
| backend-ci | worker-test | success |
| backend-ci | compose-validate | success |
| frontend-ci | web-check | success |

## 9. 数据库治理状态

本次实施未触碰数据库，红线状态保持有效：

| 项 | 状态 |
| --- | --- |
| GD-06 | DEFER |
| GD-07 | HOLD |
| G0 / Design Gate | HOLD |
| B1 / B2 / B3 | NOT AUTHORIZED |
| ORM / Alembic | NOT AUTHORIZED |
| DDL / DML | NOT AUTHORIZED |

- 未连接本地业务 PostgreSQL，未访问九张业务表。
- 未新增或修改 ORM 模型、Migration。
- 未执行 DDL、DML、upgrade、downgrade。
- 未修改 RLS、数据库角色或权限。
- 未替换 `InMemory` 实现，未删除或回滚任何历史代码与 migration。

## 10. 未完成事项与风险

1. 数据持久化未实现：受数据库治理红线约束，当前仅内存存储，重启即丢失；后续需在 GD-06/GD-07 与 B1 授权解除后补充持久化层与迁移。
2. 附件仅有元数据字段，未接对象存储。
3. 未接入正式身份认证、审批流与授权：界面已明确提示，所有操作人字段为自由文本。
4. 内部审查、监测预警、事件登记均为内部台账，不具备法定效力；危大工程监测阈值完全依赖项目输入参数，系统不提供法规默认阈值。
5. 前端测试通过 `vi.mock` 模拟 API，未做真实前后端联调端到端测试（CI 的 api-test 与 web-check 分别独立验证）。
