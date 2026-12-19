# P1-INTEGRATION-007 施工日志与劳务班组管理联动

## 概述

打通「施工日志人员投入 → 劳务公司 / 劳务班组 → 班组详情反向查询施工日志投入摘要」的双向只读追溯链路，
现场人员投入仍为施工日志内的快照，不触碰劳务模块正式考勤与人员档案。

- 基线：`455ff776eea4a131322fab7c4484590c471b6c90`
- 功能提交：`5158b85bb02bcb2262ba50fecfb46cc56fc1c23f`（feat(integration): link site logs with labor teams）
- 分支：`main`

## 实现内容

### 后端

- `apps/api/app/modules/site_log.py`
  - `LaborInput` / `LaborRecord` 新增可选 `company_id`、`team_id`，原有 `labor_company`、`team`、`trade`、
    `attendance_count`、`working_count`、`absence_count`、`work_content`、`remark` 全部保留，旧接口结构不变。
  - 新增 `LaborCompanyLookup` / `LaborTeamLookup` 协议与仓储注入；`set_labor_records` 采用三阶段写入：
    锁内校验日志可写 → **释放 SiteLog 锁**后逐条做劳务组织关联校验 → 重新加锁原子写入。
  - `_resolve_labor_org` 校验规则：`company_id` / `team_id` 必须属于当前项目；同时传入时班组必须隶属所选公司；
    仅传 `team_id` 时从班组资料取所属公司；不存在或校验不可用统一以 `BusinessRuleError` 明确拒绝；
    解除关联只清空 ID，投入记录本身保留；全过程不写劳务公司 / 班组资料。
- `apps/api/app/modules/labor.py`
  - 新增只读摘要 `SiteLogLaborUsage`（日志 ID / 编号 / 日期 / 施工地点 / 班组 / 工种 / 出勤 / 实作 / 缺勤 / 工作内容 / 备注）。
  - `Team` 新增 `site_log_usages`；`InMemoryLaborRepository` 注入只读 `site_log_labor_usage_lookup`。
  - `get_team` 在锁内复制 Team、**释放 Labor 锁**后调用 Lookup，用 `model_copy(..., deep=True)` 写入摘要，
    避免仓储内部对象被外部修改，也不造成双向递归。
- `apps/api/app/main.py`
  - 真实装配 `labor_company_lookup` / `labor_team_lookup`（经 `app.state.labor_repository`）与
    `build_labor_usage_lookup`（只读 `site_log_repository.list_raw_logs(project_id)`，按 `record.team_id` 精确匹配，
    仅当前项目；自由文本记录不会归属到班组）；Lookup 缺失时安全降级。
- 跨仓储锁顺序：SiteLog 写路径与 Labor 详情路径均在各自本地锁释放后才调用对方 Lookup，
  不存在 SiteLog 锁 → Labor 锁 → SiteLog 锁反转；返回数据均深拷贝。

### 前端

- `apps/web/src/lib/site-log-api.ts`：`LaborRecord` / `LaborInput` 增加 `company_id`、`team_id`。
- `apps/web/src/lib/api-client.ts`：新增 `SiteLogLaborUsage`，`LaborTeam` 增加 `site_log_usages`，
  新增 `getLaborTeam(projectId, teamId)`（班组详情来源）。
- `apps/web/src/app/(app)/site-logs/sections.tsx`
  - 人员投入每行新增「劳务公司」「劳务班组」下拉，选项来自 `listLaborCompanies` / `listLaborTeams`（当前项目）。
  - 班组按当前行公司过滤；切换公司清空班组；编辑回显已有公司 / 班组；空选项提交 `null` 实现解除关联；
    未关联时保留自由文本录入；组织加载失败单独提示；保存失败由 workspace 展示后端真实错误。
- `apps/web/src/app/(app)/site-logs/site-logs-workspace.tsx`：支持 `?logId=` 深链定位来源施工日志。
- `apps/web/src/app/(app)/labor/labor-person-sections.tsx`
  - 班组详情新增「施工日志投入记录」只读表格：日期、日志编号、施工地点、工种、出勤 / 实作 / 缺勤人数、工作内容。
  - 每条提供「查看来源日志」入口（`/site-logs?logId=...`）；无记录显示明确空状态。

## 治理边界（本阶段遵守）

- 继续使用 InMemory Repository，未新增 ORM、Alembic migration、业务数据库表，未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作；未改变 GD-06=DEFER、GD-07=HOLD、G0=HOLD、B1/B2/B3=NOT AUTHORIZED 状态。
- 施工日志人员投入仅为现场记录快照：不生成 / 修改考勤记录，不计算或修改工资，不修改人员进场 / 退场、
  班组成员关系、人员档案，不生成工资支付 / 结算数据，不用日志人数覆盖劳务模块人数，不作为正式考勤。
- 关联查询限定当前项目：跨项目公司 / 班组拒绝；反向摘要只统计显式 `team_id` 关联的记录。

## 变更文件统计

11 个文件变更，+948 / -36：

```
apps/api/app/main.py                               |  46 +-
apps/api/app/modules/labor.py                      |  33 +-
apps/api/app/modules/site_log.py                   |  70 +-
apps/api/tests/test_site_log_labor_link.py         | 382 ++++
apps/web/src/app/(app)/labor/labor-person-sections.tsx |  56 +-
apps/web/src/app/(app)/site-logs/sections.tsx      | 138 +-
apps/web/src/app/(app)/site-logs/site-logs-workspace.tsx |  10 +
apps/web/src/lib/api-client.ts                     |  21 +
apps/web/src/lib/site-log-api.ts                   |   4 +
apps/web/tests/components/labor-workspace.test.tsx |  41 +
apps/web/tests/components/site-logs-workspace.test.tsx | 183 +-
```

## 测试结果

### 后端（本地）

| 项目 | 结果 |
| --- | --- |
| `tests/test_site_log_labor_link.py` 专项 16 项 | 16 passed（真实 Repository + 真实 `create_app()`，含 2 项并发超时保护） |
| `tests/test_site_log.py` / `tests/test_labor.py` / WBS 及已有关联回归 | 全部通过 |
| 后端全量 pytest | 全部通过（`test_infra_connections.py`、`test_b1_database.py` 与 health 真实依赖用例按既有数据库测试限制跳过，非本阶段引入） |
| Ruff | All checks passed |
| Mypy | Success: no issues found in 58 source files |

### 前端（本地）

| 项目 | 结果 |
| --- | --- |
| 新增前端专项测试（8 项） | 全部通过（site-logs 5 项、labor 3 项） |
| 前端全量 Vitest | 318 passed（26 个测试文件） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### GitHub Actions（CI 实际结果）

| Workflow | Run ID | 结果 |
| --- | --- | --- |
| backend-ci | 50465485467 | success（api-test / worker-test / compose-validate 全部 success） |
| frontend-ci | 50465485481 | 首次 web-check 因 `changes-workspace.test.tsx` 一个无关用例 flaky 失败（本地全量及单测均通过）；重跑后 success |

## 新增专项测试覆盖

### 后端（16 项）

1. 人员投入记录成功关联同项目劳务公司。
2. 人员投入记录成功关联同项目班组。
3. 班组与劳务公司归属不一致时拒绝。
4. 跨项目公司关联拒绝。
5. 跨项目班组关联拒绝。
6. 不存在的公司或班组拒绝。
7. 解除关联后人员投入记录保留。
8. 修改人员投入记录正确更新关联。
9. 班组详情能够反向查询关联日志。
10. 多日志、多班组摘要准确。
11. 未关联班组的自由文本记录不会进入班组摘要。
12. 项目之间数据严格隔离。
13. 关联操作不修改正式考勤记录。
14. 关联操作不修改劳务公司 / 班组资料，也不修改工资数据。
15. 并发关联与班组详情查询不会死锁（20 秒超时保护）。
16. 并发写入时摘要与实际记录保持一致（20 秒超时保护）。

### 前端（8 项）

1. 人员投入可选择劳务公司与班组并回显已有组织。
2. 切换劳务公司后班组选项按公司过滤。
3. 解除组织关联时提交 `null` 并保留记录字段。
4. 保存失败时展示后端真实错误。
5. 未关联时继续支持自由文本录入。
6. 班组详情展示施工日志投入摘要与来源日志入口。
7. 班组详情无关联投入记录时展示空状态。
8. 来源施工日志深链跳转（`/site-logs?logId=...`）。

## 交付状态

已完成实现与推送，**等待负责人验收，不自行宣布阶段正式关闭**。

---

## FIX-01：补齐劳务组织关联有效性校验

修复基线：`5063a1325458acead7886ba73ffba177020f2f7d`

### 修复内容（仅定点修复）

- `apps/api/app/modules/site_log.py`
  - 新增私有 `_resolve_labor_company`，在锁外统一校验劳务公司：存在、属于当前项目、状态为 `active`；
    任一不满足即抛出明确 `BusinessRuleError`，不静默接受。
  - `_resolve_labor_org`：
    - 显式 `company_id`：改用 `_resolve_labor_company` 校验项目归属与 active 状态。
    - 仅传 `team_id`：校验班组存在、属于当前项目且状态为 `active`；若班组有 `company_id`，
      再次调用 `_resolve_labor_company` 校验派生公司存在、同项目且为 `active`；
      班组无所属公司时允许仅关联班组，`company_id` 保持 `null`。
    - 同时传 `company_id` + `team_id`：在原有「班组 `company_id` 必须等于传入 `company_id`」规则之上，
      同时校验公司与班组均为 active 且属于当前项目，不允许自由文本绕过 ID 校验。
    - 解除关联（`company_id` / `team_id` 为 `null`）仍保留人员投入记录及原有文本字段，
      不写劳务公司、班组、考勤、工资或人员档案。
  - 跨仓储调用仍全部发生在 SiteLog 锁之外，未引入双仓储锁嵌套；`labor_team_lookup` 触发的
    `get_team` 反向查询仍在 Labor 锁释放后执行。
- 未修改前端、API 路径、请求结构、历史关联记录或其他已验收模块。

### 新增专项测试（后端 8 项，均使用真实 Repository + 真实 `create_app()`）

1. 显式关联已停用劳务公司，拒绝。
2. 仅传 `team_id`，班组所属公司已停用，拒绝。
3. 仅传 `team_id`，班组所属公司不存在，拒绝。
4. 仅传 `team_id`，班组所属公司 ID 指向其他项目，拒绝。
5. 仅传 `team_id`，班组无所属公司，允许关联且 `company_id=null`。
6. 已有关联历史记录不因公司停用而被自动删除或修改。
7. 所有失败操作不得造成部分写入（一条有效 + 一条无效整体拒绝，日志无记录）。
8. 关联已停用班组，拒绝（补充覆盖班组 active 校验）。

### FIX-01 验证结果

| 项目 | 结果 |
| --- | --- |
| `tests/test_site_log_labor_link.py` | 24 passed（原 16 + 新增 8） |
| `tests/test_site_log.py` / `tests/test_labor.py` | 全部通过 |
| 后端全量 pytest | 全部通过（沿用既有数据库测试限制） |
| Ruff | All checks passed |
| Mypy | Success: no issues found in 58 source files |
| 前端全量 Vitest | 318 passed（26 个测试文件） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

### FIX-01 治理边界

维持 InMemory Repository；未新增 ORM、Alembic migration、业务数据库表；未执行 DDL/DML；
未连接业务 PostgreSQL 执行写操作；未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态。

### FIX-01 提交

- 功能提交：`4c718d8829df6e4bfec177bcd886ae9c63554adf`（fix(integration): validate active labor organization links）
- 报告提交：本文件所在提交（docs(reports): record integration 007 link validation fix）
- GitHub Actions（真实结果）：
  - backend-ci Run ID `50468122485`（SHA `4c718d8`）：success；Job `api-test` / `worker-test` / `compose-validate` 全部 success。
  - frontend-ci：本轮未触发（工作流仅监听 `apps/web/**`、`pnpm-lock.yaml`、`pnpm-workspace.yaml` 与自身文件变更，
    本轮未修改前端）；前端全量 Vitest / ESLint / TypeScript / Next.js production build 均已在本地验证通过。

FIX-01 完成后等待负责人验收，不自行宣布阶段关闭。
