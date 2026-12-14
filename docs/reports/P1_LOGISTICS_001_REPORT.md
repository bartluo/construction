# P1-LOGISTICS-001 后勤管理模块实施报告

## 一、交付信息

| 项目 | 值 |
| --- | --- |
| 仓库 | https://github.com/bartluo/construction.git |
| 分支 | `main` |
| 开发基线 | `08a0deecf1aeddcd4b0344fa646721bcc08aa961` |
| fetch 核对 | 开发前与提交前均执行 `git fetch origin`，远程 `main` 与本地基线一致，无他人新增提交 |
| 功能代码 HEAD | `6b74cdcd94936a623cffb257ee4234462b8a59d6` |
| 功能代码提交 | `6b74cdc feat(logistics): deliver site logistics module` |
| 报告提交 | `1d3b521 docs(logistics): add P1 logistics delivery report` |
| 存储方式 | 进程内内存存储（`InMemoryLogisticsRepository`）；服务重启后数据全部丢失 |
| 数据库 | 未接入任何数据库，未新增 ORM 或 Migration，未执行任何 DDL/DML |

本阶段未修改已验收的项目管理、WBS、成本、采购和物料模块的业务实现。`apps/api/app/main.py` 仅新增 4 行注册（导入 router、导入 Repository、`app.state` 初始化、`include_router`）。

## 二、功能完成清单

### 1. 后勤资源档案

- 支持新增、编辑、详情、列表、停用、转维修、恢复正常、报废和受控删除。
- 编码由后端在锁内按 `LRS-YYYYMMDD-NNNN` 自动生成，项目内唯一；前端不提交编码。
- 字段包含名称、分类、规格、数量、单位、存放位置、负责人、启用日期、状态和备注。
- 状态机：`normal → repairing → normal`、`normal/repairing → disabled`、`normal/disabled/repairing → scrapped`。
- 已停用资源不可再转维修；`scrapped` 为终态。
- 存在维修单引用（业务历史）的资源禁止删除，返回 409。
- 列表支持按状态、分类和关键词搜索。

### 2. 临建设施

- 支持新增、编辑、详情、列表、删除和状态动作。
- 编码格式 `FAC-YYYYMMDD-NNNN`，项目内唯一。
- 字段包含名称、类型、所在区域、位置、容量（人数）、负责人、状态和备注。
- 状态动作：启用、停用、转维修、报废；`scrapped` 为终态，不可再启用。
- 详情页返回完整状态变更历史（动作、前后状态、操作人、时间、原因）。
- 支持按类型、区域、状态和关键词筛选。

### 3. 后勤服务申请

- 覆盖 7 类申请（食堂、住宿、通勤、办公、保洁、安保、其他）。
- 支持草稿新增、编辑、提交、撤回、列表、详情和筛选分页。
- 仅 `draft` 状态可编辑；提交后不可覆盖（修改返回 422）。
- 撤回必须填写原因，并写入申请流转记录。
- 申请被派发为后勤任务后状态变为 `converted`，不可再提交或撤回。
- 列表支持状态、类型、紧急程度和关键词筛选。

### 4. 后勤任务派发

- 任务状态：`pending`（待派发）→ `processing`（处理中）→ `pending_acceptance`（待验收）→ `completed`（已完成）。
- 支持派发（关联服务申请）、接收处理、提交完成、验收通过、退回处理、取消。
- 退回必须填写原因，任务回到 `pending` 并记录 `return_reason` 与流转事件。
- 已完成任务不可重复完成、验收或退回，相关动作返回 422；重复接收为幂等操作，不追加事件。
- 每个动作记录完整的流转时间（派发、开始、完成、验收、取消）。
- 支持按状态、责任人、部门和超期筛选，超期按计划完成时间判定。

### 5. 维修维护

- 维修单状态：`pending → processing → completed → accepted`。
- 字段包含设施或资源、申请人、故障描述、维修人员、维修材料、费用、开始时间、完成时间、维修前状态、维修后状态、维修结果和验收记录。
- 维修开始时设施状态写入 `before_status` 并转为 `repairing`；完工时记录 `after_status` 并回写设施状态。
- 同一设施存在 `pending`/`processing` 维修单时，新建维修返回 409，提示“该设施存在进行中的维修单”。
- 支持派发、开始、完工、验收四个动作，全部动作写入维修历史。
- 费用使用 `Decimal`，保留两位小数，`ROUND_HALF_UP`。

### 6. 巡检管理

- 巡检单状态：`draft → scheduled → completed`。
- 字段包含标题、设施、区域、计划日期、实际巡检日期、责任人、巡检项列表、状态和备注。
- 巡检项记录序号、名称、结果（正常/异常）和问题描述。
- 支持新增计划、编辑、排期确认、结果登记和详情。
- 完成后的巡检单不可再编辑；重复完成不覆盖已有结果。
- 异常项可转为维修单：仅 `completed` 且存在异常项时允许，同一巡检仅可转换一次（第二次 409，无异常项 422）。
- 生成的维修单记录 `linked_inspection_id`，故障描述追加“（来源巡检 CODE：问题）”。
- 统计提供巡检总数、完成数、完成率与异常项数。

### 7. 后勤费用登记

- 费用状态：`draft → confirmed → adjusted`。
- 覆盖 8 类费用（水、电、燃气、通信、食堂、住宿、交通、其他）。
- 字段包含类型、金额、发生日期、供应商、说明、关联设施、部门和经办人。
- 金额使用 `Decimal` 两位小数；前端校验最多两位小数。
- 仅 `draft` 可编辑；确认后不得覆盖，只能通过“调整”生成新单据（记录 `adjustment_of_id` 与调整原因，原单变为 `adjusted`，金额允许为负）。
- 支持按月份、类型、设施、部门和关键词查询。
- 提供费用汇总：按类型统计、按月统计、总额与单据数。
- 与正式成本库不打通，不写入成本模块任何数据。

### 8. 服务评价

- 仅 `completed` 的后勤任务可评价。
- 字段包含任务、评价人、评分（1–5）、评价内容和评价时间。
- 同一任务仅允许一次有效评价，重复提交返回 409。
- 提供评价统计：评价数、平均分与评分分布。

### 9. 后勤总览统计

- `GET /overview` 由后端实时计算，前端不做任何静态假数据。
- 返回字段：资源数及各状态数量、设施数及各状态数量、待处理申请数、处理中任务数、待验收任务数、超期任务数、维修总数与完成数及完成率、巡检总数与完成数及完成率、异常项数、当月费用总额、评价数与平均分。

## 三、后端设计

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/logistics.py` | 领域模型、状态机、`LogisticsRepository` Protocol 与 `InMemoryLogisticsRepository` |
| `apps/api/app/api/logistics.py` | 路由 `prefix="/projects/{project_id}/logistics"`，挂在 `/api/v1` |
| `apps/api/tests/test_logistics.py` | 15 个测试函数，覆盖 17 项要求 |

- Repository 采用 Protocol + 内存实现，后续可替换为数据库实现（本阶段未做，且未获授权）。
- 所有写操作在单把 `RLock` 内完成：校验 → 编号生成 → 状态流转 → 全部写入；任一步失败不产生部分写入。
- 读操作返回 `model_copy(deep=True)`，调用方无法修改仓库内部状态。
- 编号在锁内生成，8 线程 20 并发创建资源编码全部唯一。
- 金额 `Decimal` 两位小数 `ROUND_HALF_UP`，数量三位小数。
- 所有查询与写入强制带 `project_id`，项目之间完全隔离（项目不存在返回 404）。
- 单据提交后不可覆盖，状态流转与操作记录不可篡改。
- 错误映射沿用既有约定：`NotFoundError` → 404、`BusinessRuleError` → 422、`ConflictError` → 409。

## 四、API 清单

统一前缀：`/api/v1/projects/{project_id}/logistics`

| 资源 | 端点 |
| --- | --- |
| 总览与统计 | `GET /overview`、`GET /stats` |
| 资源档案 | `GET /resources`、`POST /resources`、`GET /resources/{id}`、`PATCH /resources/{id}`、`POST /resources/{id}/disable`、`POST /resources/{id}/repair`、`POST /resources/{id}/normalize`、`POST /resources/{id}/scrap`、`DELETE /resources/{id}` |
| 临建设施 | `GET /facilities`、`POST /facilities`、`GET /facilities/{id}`、`PATCH /facilities/{id}`、`POST /facilities/{id}/status`、`GET /facilities/{id}/history`、`DELETE /facilities/{id}` |
| 服务申请 | `GET /requests`、`POST /requests`、`GET /requests/{id}`、`PATCH /requests/{id}`、`POST /requests/{id}/submit`、`POST /requests/{id}/withdraw` |
| 任务派发 | `GET /tasks`、`POST /tasks`、`GET /tasks/{id}`、`POST /tasks/{id}/start`、`POST /tasks/{id}/complete`、`POST /tasks/{id}/accept`、`POST /tasks/{id}/return`、`POST /tasks/{id}/cancel` |
| 维修维护 | `GET /maintenances`、`POST /maintenances`、`GET /maintenances/{id}`、`POST /maintenances/{id}/dispatch`、`POST /maintenances/{id}/start`、`POST /maintenances/{id}/complete`、`POST /maintenances/{id}/accept` |
| 巡检管理 | `GET /inspections`、`POST /inspections`、`GET /inspections/{id}`、`PATCH /inspections/{id}`、`POST /inspections/{id}/schedule`、`POST /inspections/{id}/complete`、`POST /inspections/{id}/convert-maintenance` |
| 后勤费用 | `GET /expenses`、`GET /expenses/summary`、`POST /expenses`、`GET /expenses/{id}`、`PATCH /expenses/{id}`、`POST /expenses/{id}/confirm`、`POST /expenses/{id}/adjust` |
| 服务评价 | `GET /evaluations`、`GET /evaluations/summary`、`POST /evaluations` |

## 五、前端页面

路由：`/logistics`（`apps/web/src/app/(app)/logistics/page.tsx`，`PermissionGate permission="logistics:site_diary:read"`）。

| 文件 | 内容 |
| --- | --- |
| `logistics-workspace.tsx` | 主容器：项目选择、内存存储提示、加载/错误与重试、10 个分区 tab、并发加载、项目切换清空旧数据、防重复提交 |
| `catalog-sections.tsx` | 后勤总览、后勤资源档案、临建设施 |
| `document-sections.tsx` | 服务申请、任务派发、维修维护 |
| `finance-sections.tsx` | 巡检管理、后勤费用、服务评价、后勤统计 |
| `form.tsx` | 通用表单字段、筛选条、分页 |
| `shared.ts` | 中文标签与色调映射、金额/数量校验、时间与格式化 |
| `types.tsx` | 分区定义、`SectionProps`、统计卡、详情面板、事件时间线 |

十个分区：后勤总览、后勤资源档案、临建设施、服务申请、任务派发、维修维护、巡检管理、后勤费用、服务评价、后勤统计，全部对接真实 API。

交互要求落实：

- 新增、编辑、详情、搜索、筛选、分页均在对应分区实现。
- 状态与流转记录以 `StatusBadge` 与事件时间线展示。
- 加载中、空状态、错误提示与重试按钮齐备；加载失败时不再渲染旧数据。
- 重要操作（停用、报废、删除、提交、撤回、退回、取消、确认费用、异常转维修、提交评价）均经 `ConfirmDialog` 二次确认。
- `run()` 通过同步 ref 加锁，提交过程中重复点击不会重复调用接口。
- 切换项目时清空全部旧数据并重新加载，分区回到“后勤总览”。
- 页面顶部固定展示内存存储重启丢失提示，统计区数据全部来自后端。

UI 组件改动：`apps/web/src/components/ui/confirm-dialog.tsx` 增加可选 `children` 插槽（渲染在说明与按钮之间），用于撤回原因、退回原因、评分等确认表单；现有调用不受影响。

## 六、Repository 实现说明

- `LogisticsRepository`：定义资源、设施、申请、任务、维修、巡检、费用、评价与总览的方法签名。
- `InMemoryLogisticsRepository`：基于字典 + 单把 `RLock`，`_next_code` 在锁内按“前缀 + 日期 + 序号”生成并保证项目内唯一。
- 领域对象为 Pydantic v2 模型，构造时即完成字段与金额校验。
- 所有状态流转集中在领域函数中，API 层只做参数解析、项目校验与错误映射。

**这是内存实现，不是生产持久化。** 服务重启后所有后勤数据丢失；本阶段未获授权接入数据库，因此未提供任何 ORM 模型、Migration 或数据库 Repository。

## 七、测试结果

### 后端

| 命令 | 结果 |
| --- | --- |
| `python -m ruff check .` | 通过 |
| `python -m mypy app` | 通过 |
| `python -m pytest --ignore=tests/test_b1_database.py` | 193 passed，0 failed，0 error，0 skipped |
| `python -m ruff format --check app/modules/logistics.py app/api/logistics.py tests/test_logistics.py app/main.py` | 通过 |

`tests/test_b1_database.py` 为数据库治理阶段既有测试，本阶段未改动数据库，本地按既有约定排除（CI `api-test` 的覆盖范围与本阶段无关）。

`apps/api/tests/test_logistics.py` 覆盖的 17 项：

1. 资源新增、修改、停用与编码唯一
2. 资源转维修、恢复、报废与删除保护
3. 临建设施新增、修改、状态变更与历史
4. 服务申请草稿、提交、撤回与提交后不可覆盖
5. 任务派发与完整流转
6. 任务退回与重新处理
7. 任务筛选与超期判定
8. 维修申请与维修历史
9. 同一设施重复维修校验
10. 巡检计划与记录
11. 异常巡检转维修（仅一次、仅异常项）
12. 费用精度（Decimal 两位小数）
13. 费用确认与调整
14. 评价仅限已完成任务且不可重复
15. 总览统计正确性
16. 项目隔离
17. 并发编号唯一与失败无部分写入

### 前端

| 命令 | 结果 |
| --- | --- |
| `npx tsc --noEmit` | 通过 |
| `npx eslint src tests` | 通过（0 error / 0 warning） |
| `npx vitest run` | 113 passed |
| `npx next build` | 通过，`/logistics` 静态生成 |

`apps/web/tests/components/logistics-workspace.test.tsx` 覆盖：真实接口加载与 10 分区切换、新增资源后重新加载、停用二次确认、申请提交后不可编辑、撤回必须填写原因、任务派发与接收流转、退回必须填写原因、已完成任务不再显示流转按钮、重复维修后端冲突提示、金额两位小数校验与确认、未完成任务不可评价、项目切换清空并重新加载、加载失败与重试、提交中禁止重复提交、无项目空提示。

既有前端测试全部保持通过，未删除或跳过任何测试。

## 八、CI 结果

提交 `6b74cdcd94936a623cffb257ee4234462b8a59d6` 触发的真实 GitHub Actions 运行：

| Workflow | Run ID | 结论 | Job |
| --- | --- | --- | --- |
| backend-ci | 49284912196 | success | api-test success、worker-test success、compose-validate success |
| frontend-ci | 49284912443 | success | web-check success |

两个 Workflow 的 Job 全部为 `success`。未删除测试、未降低标准、未跳过失败 Job、未修改 CI 规则。CI 中仅出现 `actions/checkout@v4` 等 Action 的 Node.js 20 弃用提示（annotation），不影响结论。

**CI 通过仅代表代码质量门通过，不构成数据库实施授权。** GD-06 仍为 DEFER，GD-07 仍为 HOLD，G0/Design Gate 仍为 HOLD，B1/B2/B3 仍未获授权，ORM/Alembic 与 DDL/DML 仍未获授权。

## 九、变更文件

新增：

- `apps/api/app/modules/logistics.py`
- `apps/api/app/api/logistics.py`
- `apps/api/tests/test_logistics.py`
- `apps/web/src/app/(app)/logistics/logistics-workspace.tsx`
- `apps/web/src/app/(app)/logistics/catalog-sections.tsx`
- `apps/web/src/app/(app)/logistics/document-sections.tsx`
- `apps/web/src/app/(app)/logistics/finance-sections.tsx`
- `apps/web/src/app/(app)/logistics/form.tsx`
- `apps/web/src/app/(app)/logistics/shared.ts`
- `apps/web/src/app/(app)/logistics/types.tsx`
- `apps/web/tests/components/logistics-workspace.test.tsx`

修改：

- `apps/api/app/main.py`（4 行注册）
- `apps/web/src/app/(app)/logistics/page.tsx`（占位替换为真实工作区）
- `apps/web/src/lib/api-client.ts`（新增后勤类型与接口函数）
- `apps/web/src/components/ui/confirm-dialog.tsx`（新增可选 `children` 插槽）

## 十、已知限制

1. 后勤数据全部保存在服务进程内存中，重启即丢失，不具备生产持久化能力。
2. 未接入数据库：无 ORM 模型、无 Alembic Migration、无 Repository 数据库实现（均未获授权）。
3. 后端列表接口一次返回该项目全部后勤数据，未做服务端分页；前端在本地进行筛选与分页。
4. 页面沿用既有 `PermissionGate` 的权限占位机制，没有正式登录与审批授权流程。
5. 巡检转换生成的维修单默认 `repair_materials=""`、`cost=0.00`，需在维修派发阶段补充。
6. 后勤费用与正式成本库不打通，不参与成本核算。
7. 服务评价只支持 1–5 分整数评分与文字内容，不含附件或图片。
