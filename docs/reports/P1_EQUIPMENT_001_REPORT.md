# P1-EQUIPMENT-001 施工设备管理模块 — 交付报告

## 1. 基本信息

| 项目 | 内容 |
| --- | --- |
| 任务编号 | P1-EQUIPMENT-001 |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | `main` |
| 开工前远程 main HEAD | `073b508f6f1cd6eb1eec4e46d6dcd540805534a6`（与任务指定基线一致，开工时 `git fetch origin --prune` 确认无变化，工作区干净） |
| 实际开发基线 SHA | `073b508f6f1cd6eb1eec4e46d6dcd540805534a6` |
| 功能代码提交 SHA | `a3519f8bfe39d59e19bbccea3812c7c1cf869380` |
| 最终 HEAD（功能提交推送后） | `a3519f8bfe39d59e19bbccea3812c7c1cf869380`（本报告随文档提交后 HEAD 前移，功能代码 SHA 不变） |
| 提交说明 | `feat(equipment): 新增施工设备管理模块（档案、进退场、使用、检查、保养、故障维修、调拨、费用与预警）` |
| 上一阶段 | P1-SAFETY-001（已正式验收关闭） |

未覆盖、未回滚任何已推送工作；未删除或修改历史代码与 Migration。

## 2. 变更文件清单

后端：

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/api/app/modules/equipment.py` | 新增（3779 行） | 领域模型、状态机、`EquipmentRepository` Protocol、`InMemoryEquipmentRepository`（`threading.RLock`） |
| `apps/api/app/api/equipment.py` | 新增（679 行） | 47 个 REST 路由，统一响应/异常，内存存储与检验边界说明 |
| `apps/api/tests/test_equipment.py` | 新增（1049 行） | 30 项设备专项测试 |
| `apps/api/app/main.py` | 修改（+22 行） | 注册 `app.state.equipment_repository`、只读关联 lookup 注入、挂载 equipment 路由 |

前端：

| 文件 | 变更 | 说明 |
| --- | --- | --- |
| `apps/web/src/app/(app)/equipment/page.tsx` | 新增（21 行） | 页面入口 + `PermissionGate`（`equipment:asset:read`） |
| `apps/web/src/app/(app)/equipment/equipment-workspace.tsx` | 新增（359 行） | 工作台：项目切换、并发加载、`savingRef` 防重复提交、13 分区 tablist、加载/错误/重试、内存存储提示 |
| `apps/web/src/app/(app)/equipment/types.tsx` | 新增（401 行） | 共享类型、分区定义、枚举标签与色调、格式化函数 |
| `apps/web/src/app/(app)/equipment/ui.tsx` | 新增（255 行） | 通用展示组件（StatCard、Pill、DetailPanel、EventTimeline、ConfirmButton、Field、Table 等） |
| `apps/web/src/app/(app)/equipment/assets-sections.tsx` | 新增（707 行） | 设备总览、设备分类、设备档案 |
| `apps/web/src/app/(app)/equipment/entry-usage-sections.tsx` | 新增（739 行） | 设备进场、设备使用、设备检查 |
| `apps/web/src/app/(app)/equipment/maintenance-repair-sections.tsx` | 新增（760 行） | 设备保养、故障管理、维修管理 |
| `apps/web/src/app/(app)/equipment/transfer-exit-cost-sections.tsx` | 新增（573 行） | 设备调拨、设备退场、设备费用 |
| `apps/web/src/app/(app)/equipment/archive-sections.tsx` | 新增（210 行） | 设备档案与预警 |
| `apps/web/src/lib/api-client.ts` | 修改（+1135 行） | equipment 段 API 类型与请求函数 |
| `apps/web/src/lib/permissions/codes.ts` | 修改（+38 行） | 38 个 `equipment:*` 权限码 |
| `apps/web/src/lib/navigation/menu.ts` | 修改（+6 行） | 侧边菜单「设备管理」入口 |
| `apps/web/tests/components/equipment-workspace.test.tsx` | 新增（865 行） | 18 项前端测试 |

合计 17 个文件、新增 11598 行、删除 0 行。

## 3. 功能完成情况

目标闭环「设备档案 → 进场 → 验收 → 分配 → 使用 → 检查 → 保养计划 → 保养执行 → 故障报修 → 维修处理 → 维修验收 → 调拨 → 退场 → 档案与统计」已全部打通，前端 13 个分区均调用真实后端 API，不使用前端模拟业务数据。

| 编号 | 功能 | 状态 | 实现要点 |
| --- | --- | --- | --- |
| ① | 设备管理总览 | 完成 | `GET /overview` 由后端计算设备总数、在场、退场、待验收、使用中、闲置、故障、待保养、逾期未保养、待维修、利用率、故障率、维修次数与费用、分类统计、状态分布、进退场趋势；前端只渲染 |
| ② | 设备档案 | 完成 | 完整 CRUD + 停用；编号 `EQP-YYYYMMDD-NNNN` 在 Repository 锁内生成，并发唯一；停用/退场后历史记录保留 |
| ③ | 设备分类与基础字典 | 完成 | 9 类字典（分类/类型/用途/状态/计量单位/来源/检查类型/保养类型/故障类型），内置默认项（`DEFAULT_CATEGORIES`）并允许项目扩展；字典项可停用且不影响历史引用 |
| ④ | 设备进场管理 | 完成 | 进场登记后设备进入 `pending_acceptance`；验收通过→`idle`，不通过必须填写原因；未验收不可分配；进场记录保留完整历史 |
| ⑤ | 设备使用与项目分配 | 完成 | 分配项目/施工区域/责任人，只读关联 WBS 任务；一台设备同时只能有一条活动使用任务（冲突拦截）；台班与工作量记录；结束使用追加历史；归档记录不可修改 |
| ⑥ | 设备检查 | 完成 | 日常/定期/专项/进场/退场五类；结果由后端按 `items` 推导（合格/不合格/不适用）；不合格可转故障或维修申请；检查计划台账；界面明示内部检查不替代法定特种设备检验 |
| ⑦ | 设备保养管理 | 完成 | 保养计划（周期、类型、项目、计划日期）；同一设备存在有效保养任务时拒绝重复创建；完成后回写实际日期与下次保养日期；逾期可查询统计；修改计划日期不掩盖历史逾期 |
| ⑧ | 设备故障与维修 | 完成 | 故障登记（类型/严重程度/影响/停用/安全风险引用）；维修状态机 `reported → assigned → repairing → pending_acceptance → completed`，另设 `returned`、`cancelled`；验收不通过退回维修；未验收不可恢复使用；过程事件追加 |
| ⑨ | 设备调拨 | 完成 | 调出/调入项目、原因、日期、双方责任人、调拨验收；有未结束使用任务禁止调拨；调拨历史不可覆盖；**仅单项目 Repository 范围内的业务记录，未建立跨项目组织授权** |
| ⑩ | 设备退场 | 完成 | 退场申请、原因、日期、退场验收；存在未完成维修或保养任务时阻止退场（或需明确强制关闭并填写处理说明）；退场后禁止分配；历史完整保留 |
| ⑪ | 设备费用与统计 | 完成 | 租赁/维修/保养/使用/其他费用；按设备、分类、来源、月份统计；自有与租赁对比；全部金额 `Decimal` + 两位小数 |
| ⑫ | 设备档案与预警 | 完成 | 档案聚合进退场、使用、检查、保养、故障、维修、调拨、退场、费用记录；5 类预警（保养逾期/检查逾期/故障/维修超期/闲置）均带来源单据、触发规则、截止日期与逾期天数，可追溯 |

## 4. API 清单

前缀：`/api/v1/projects/{project_id}/equipment`。成功信封 `{data, request_id, page}`，错误体 `{"error": {"code", "message", "details"}}`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/overview` | 设备总览 |
| GET | `/statistics?month=` | 设备费用与状态统计 |
| GET | `/warnings` | 预警列表（含来源与规则） |
| GET | `/archive?kind=&keyword=&equipment_id=` | 档案条目汇总（分页） |
| GET | `/equipment/{equipment_id}/archive` | 单设备完整档案 |
| GET | `/categories?kind=&keyword=` | 分类字典列表 |
| POST | `/categories` | 新增字典项 |
| PATCH | `/categories/{category_id}` | 修改/启停用字典项 |
| GET | `/equipment?status=&category=&source=&keyword=` | 设备列表（分页筛选搜索） |
| POST | `/equipment` | 创建设备档案 |
| GET | `/equipment/{equipment_id}` | 设备详情 |
| PATCH | `/equipment/{equipment_id}` | 修改设备档案 |
| POST | `/equipment/{equipment_id}/disable` | 停用设备 |
| GET | `/entries?result=&equipment_id=&keyword=` | 进场记录 |
| POST | `/entries` | 进场登记 |
| POST | `/entries/{entry_id}/accept` | 进场验收 |
| GET | `/usages?status=&equipment_id=&keyword=` | 使用记录 |
| POST | `/usages` | 设备分配 |
| POST | `/usages/{usage_id}/workloads` | 记录工作量/台班 |
| POST | `/usages/{usage_id}/end` | 结束使用 |
| GET | `/checks?type=&result=&equipment_id=` | 检查记录 |
| POST | `/checks` | 检查记录登记 |
| POST | `/checks/{check_id}/convert` | 不合格检查转故障/维修申请 |
| GET | `/check-plans` | 检查计划 |
| POST | `/check-plans` | 创建检查计划 |
| GET | `/maintenances` | 保养任务 |
| POST | `/maintenances` | 创建保养计划 |
| POST | `/maintenances/{maintenance_id}/complete` | 完成保养 |
| POST | `/maintenances/{maintenance_id}/cancel` | 取消保养 |
| GET | `/faults` | 故障记录 |
| POST | `/faults` | 故障登记 |
| GET | `/repairs` | 维修记录 |
| POST | `/repairs` | 维修申请 |
| POST | `/repairs/{repair_id}/assign` | 派工 |
| POST | `/repairs/{repair_id}/start` | 开始维修 |
| POST | `/repairs/{repair_id}/finish` | 完成维修 |
| POST | `/repairs/{repair_id}/accept` | 维修验收 |
| POST | `/repairs/{repair_id}/cancel` | 取消维修 |
| GET | `/transfers` | 调拨记录 |
| POST | `/transfers` | 创建调拨单 |
| POST | `/transfers/{transfer_id}/accept` | 调拨验收 |
| GET | `/exits` | 退场记录 |
| POST | `/exits` | 退场申请 |
| POST | `/exits/{exit_id}/accept` | 退场验收 |
| GET | `/costs` | 费用明细 |
| POST | `/costs` | 登记费用 |

## 5. 前端分区清单

`/equipment` 工作区共 13 个分区：

1. 设备总览
2. 设备档案
3. 设备分类
4. 设备进场
5. 设备使用
6. 设备检查
7. 设备保养
8. 故障管理
9. 维修管理
10. 设备调拨
11. 设备退场
12. 设备费用
13. 设备档案与预警

通用要求落实：项目下拉切换（切换后清空旧项目数据并按新项目重新加载）、加载中/空数据/错误与重试、重要操作 `window.confirm` 二次确认、`savingRef` 防重复提交、金额 `Intl.NumberFormat` 统一格式化、表单必填校验、详情面板展示完整历史与预警、顶部与分区内明示内存存储限制。

## 6. 业务状态机与核心校验规则

设备状态机：

```
pending_acceptance → idle | disabled
idle              → in_use | fault | maintenance | returned | disabled
in_use            → idle | fault | maintenance
fault             → maintenance | idle | returned
maintenance       → idle | fault | returned
returned          → （终态）
disabled          → （终态）
```

维修状态机：

```
reported → assigned | cancelled
assigned → repairing | cancelled
repairing → pending_acceptance | cancelled
pending_acceptance → completed | returned
returned → assigned | repairing | cancelled
completed / cancelled → （终态）
```

调拨状态机：`pending → accepted | rejected | cancelled`（终态不可回退）。

保养状态机：`planned → in_progress | cancelled`；`in_progress → completed | failed | cancelled`。

核心校验规则：

- 可分配设备状态仅 `idle`、`in_use`；未验收、已退场、故障、停用、保养中一律拒绝分配。
- 同一设备存在活动使用任务时拒绝新分配；存在未结束使用任务时拒绝调拨与退场。
- 进场验收不通过必须提供原因；验收通过前设备不可分配。
- 同一设备存在有效保养任务时拒绝重复创建；保养完成必须提供实际日期与责任人，并回写下次保养日期。
- 维修完成 ≠ 验收通过；验收不通过进入 `returned` 并退回维修；未验收不可恢复使用。
- 存在未完成维修或未完成保养任务时阻止退场；强制关闭必须填写处理说明。
- 检查不合格转维修只创建申请，不自动标记为已修复。
- 所有业务写入先校验后变更；异常时整体不落地（失败原子性）；编号在锁内生成；支持幂等键。

## 7. 测试与质量门真实结果

后端（`apps/api`，`.venv`）：

| 命令 | 结果 |
| --- | --- |
| `ruff check app/modules/equipment.py app/api/equipment.py tests/test_equipment.py app/main.py` | 通过 |
| `ruff format --check app/modules/equipment.py app/api/equipment.py tests/test_equipment.py` | 通过（3 files already formatted） |
| `mypy app` | `Success: no issues found` |
| `pytest tests/test_equipment.py` | **30 passed** |
| `pytest --ignore=tests/test_b1_database.py` | **274 passed, 1 failed** |

设备专项 30 项覆盖：档案创建/修改/查询、编号唯一与并发唯一、分类管理、进场登记、验收通过与不通过、未验收禁止分配、项目分配与任务冲突、使用记录与工作量、检查记录、不合格检查生成维修申请、保养计划与逾期识别、保养完成与下次日期、重复保养拦截、计划日期修改不掩盖逾期、故障登记与停用、故障设备禁止分配、维修状态机与非法跳转、维修验收通过与不通过、未验收维修禁止恢复、调拨与调拨前置条件、退场前置条件与退场后禁止分配、Decimal 金额计算、费用统计、档案历史、项目隔离、幂等键、失败无部分写入、预警可追溯、总览统计字段。

全量回归唯一失败：`tests/test_quality.py::test_rectification_overdue_marking`。该测试断言依赖 `date.today()` 与 UTC 的日期边界；已在 `git stash` 后的干净基线上单独复跑，**同样失败**，与本次设备模块改动无关（本次未修改质量模块任何文件）。失败原因是运行时段处于本地时间已跨日、UTC 仍为前一日的时间窗口，属既有测试的时区敏感性缺陷，按“只修复明确缺陷、不扩大改动范围”的原则本阶段未修改该历史测试。

前端（`apps/web`）：

| 命令 | 结果 |
| --- | --- |
| `npx eslint .` | 通过（无输出） |
| `npx tsc --noEmit` | 通过（无输出） |
| `npx vitest run` | **162 passed**（含设备 18 项） |
| `npx next build` | 成功，生成 `/equipment` 等路由 |

设备前端 18 项覆盖：加载真实接口并展示 13 分区、总览统计与趋势、档案创建/编辑/停用二次确认、分类新增、进场登记与验收（不通过必填原因）、设备分配、检查转维修申请与检查计划、保养计划创建与完成回写、故障登记、维修验收、调拨创建与验收、退场申请与验收、费用登记与统计、预警来源与规则、项目切换重载、加载失败与重试、写操作失败展示后端错误、提交中防重复提交。

## 8. GitHub Actions

提交 `a3519f8bfe39d59e19bbccea3812c7c1cf869380` 的全部 workflow 与 job 均成功：

| Workflow | Run ID | Job | 结论 |
| --- | --- | --- | --- |
| backend-ci | 49335935016 | api-test | success |
| backend-ci | 49335935016 | worker-test | success |
| backend-ci | 49335935016 | compose-validate | success |
| frontend-ci | 49335935014 | web-check | success |

核验命令：`gh run list --commit a3519f8 --json databaseId,status,conclusion,workflowName`、`gh run view <id> --json jobs`。

## 9. 数据库治理状态

| 治理项 | 状态 |
| --- | --- |
| GD-06 | `DEFER` |
| GD-07 | `HOLD` |
| G0 / Design Gate | `HOLD` |
| B1 / B2 / B3 | `NOT AUTHORIZED` |
| ORM / Alembic | `NOT AUTHORIZED` |
| DDL / DML | `NOT AUTHORIZED` |

本阶段未连接本地业务 PostgreSQL，未操作已有九张业务表，未新增 ORM 或 Alembic Migration，未执行 DDL/DML，未执行 upgrade/downgrade，未修改 RLS、数据库角色与权限，未替换 InMemory Repository，未删除或回滚历史代码与 Migration。后端全部业务仅使用 `InMemoryEquipmentRepository` 与测试替身。

## 10. 模块关联

| 关联模块 | 方式 | 说明 |
| --- | --- | --- |
| 项目 | 校验 + 隔离 | 每个设备接口先校验项目存在；数据按 `project_id` 隔离，切换项目由后端保证不串数据 |
| WBS | 只读 | 使用记录可关联 WBS 任务，只读查询，不修改任务数据 |
| 物料 | 只读 | 维修配件记录物料编号、名称与数量，不扣减库存、不绕过物料模块流程 |
| 后勤 | 只读 | 可关联场地与服务信息，不修改后勤业务数据 |
| 安全 | 只读引用 | 检查可引用安全检查/隐患记录，故障可记录安全风险；不修改安全模块历史；设备内部检查不冒充法定特种设备检验 |

## 11. 已知限制与未完成事项

1. 数据保存在应用进程内存中，服务重启即清空；无数据库、无持久化、无 ORM/Migration（受数据库治理红线约束）。
2. 无正式身份认证与权限校验：`equipment:*` 权限码仅为权限定义，不代表真实授权；页面门控为前端展示层。
3. 调拨仅建立单项目 Repository 范围内的业务记录，跨项目组织授权未正式建立，不得视为已实现跨租户授权。
4. 列表查询在页面内一次性拉取（后端默认 `limit=50`，分页能力已由后端提供），前端未做无限滚动与跨页聚合。
5. 附件仅保存元数据，不含文件上传与存储。
6. 全量后端回归存在 1 项既有失败 `tests/test_quality.py::test_rectification_overdue_marking`（时区/日期边界，干净基线同样失败），不属于本阶段范围，未修改。
