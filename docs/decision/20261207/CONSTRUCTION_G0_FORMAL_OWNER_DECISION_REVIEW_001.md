# Construction G0 正式负责人决策审议包（001）

> **本文件是技术决定的正式记录，不是批准记录，也不是实施记录。** 技术负责人已于 2026-12-07 对 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`）；项目负责人决定、决定理由、决定日期与签署栏全部保持空白，等待项目负责人逐项填写并签署。技术决定不等于项目负责人批准，不等于实施授权，不等于已实现或已验证。

---

## 0. 文件控制信息

| 字段 | 内容 |
|---|---|
| 文件编号 | G0-DECISION-REVIEW-001 |
| 文件版本 | v2.0（技术决定正式记录） |
| 编制日期 | 2026-12-07 |
| 技术决定记录日期 | 2026-12-07 |
| 对应项目 | Construction（工程建设项目管理系统） |
| 对应审议阶段 | G0 / Design Gate Review（当前为 HOLD） |
| 基线 HEAD SHA | `08e9266a70f35b44a8b86f6c2741c292db7a956d` |
| 目标分支 | `main` |
| 编制人角色 | 文档编制与证据核对（AI 辅助编制，不代表项目负责人或技术负责人签署） |
| 技术审查人角色 | 项目技术负责人（已作出 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 技术决定） |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 独立技术复核结论 | **待复核**（本轮记录技术决定，不代替独立复核） |
| 项目负责人签署 | **待签署**（见第 6 节，全部留空） |
| 生效日期 | **未生效**（待项目负责人签署后另行记录，本文件不预填） |
| 文件状态 | **TECHNICAL_DECISION_MADE — PROJECT OWNER SIGNATURE PENDING** |

**状态声明：** 本文件已记录技术负责人正式技术决定，但未取得项目负责人批准，未取得独立技术负责人复核结论，不构成 Design Gate PASS，不构成 B1/B2/B3 实施授权，不构成任何数据库实施许可。任何技术方案获批，不代表其代码或数据库对象已经实现或验证。

### 0.1 执行前基线核对记录

| 核对项 | 实际结果 |
|---|---|
| 当前完整 HEAD SHA | `08e9266a70f35b44a8b86f6c2741c292db7a956d` |
| 当前 HEAD 提交信息 | `docs(decision): revise g0 review package gate boundaries and audit fk` |
| 当前 HEAD 父提交 SHA | `97866a4bea0967ba74c02b55511c37c3bda66289` |
| 工作分支 | `main` |
| 工作区状态 | clean（`git status --porcelain=v1` 无输出） |
| 与远程 `origin/main` 关系 | 同步（`git rev-list --left-right --count origin/main...HEAD` = `0 0`） |
| 远程 `origin/main` 当前 SHA | `08e9266a70f35b44a8b86f6c2741c292db7a956d` |
| 本轮任务开始时间 | 2026-12-07（Asia/Shanghai） |
| 历史参考 HEAD | 编制基线 `7781078`；R1 修订基线 `97866a4`；本轮基线 `08e9266` |

### 0.2 源文件读取与版本记录

以下文件均已实际读取；“当前版本”记录的是该文件最后一次被修改的提交（`git log -1 -- <file>`），不是文件内自述的基线 SHA。

| # | 文件 | 当前版本（最后修改提交） | 读取结论 |
|---|---|---|---|
| 1 | `docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` | `02f8419` | 读取；历史草案，GD-01~GD-07 建议已由本文件正式化，草案保留历史 |
| 2 | `docs/audit/20261207/CONSTRUCTION_G0_FINAL_CONSISTENCY_REPORT_001.md` | `7781078` | 读取；452 条测试 0 执行、G0/G1/G2 口径 |
| 3 | `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` | `02f8419` | 读取；C-01~C-08 决策事项、B-01~B-11 前置拆分 |
| 4 | `docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` | `02f8419` | 读取；B1/B2/B3 授权边界与进入条件 |
| 5 | `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` | `bc2cfa4` | 读取；34 项台账、P0/P1/P2/P3 状态、PD/OI 状态 |
| 6 | `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` | `e0dba40` | 读取；第一批 9 表、第二批 5 表、第三批 3 表 |
| 7 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | `e7ab669` | 读取；T-001~T-452 共 452 个唯一编号，全部 NOT TESTED |
| 8 | `README.md` | `1c4f3cc` | 读取；P0-A 已完成、P0-B 设计 HOLD、业务未开始 |

### 0.3 状态必须严格区分

| 状态 | 含义 | 本文件中的体现 |
|---|---|---|
| 1. 技术负责人技术决定 | 技术负责人对技术方案作出正式决定，记录为 `TECHNICAL_DECISION_MADE` | 各 GD/SCOPE/PD-15 的“技术负责人决定”栏 |
| 2. 项目负责人待审议 | 材料已提交，项目负责人尚未作出决定 | 本文件整体状态 `PROJECT OWNER SIGNATURE PENDING` |
| 3. 项目负责人正式批准 | 项目负责人逐项书面决定并签署 | 各“项目负责人决定”栏，当前全部为“待填写” |
| 4. 获得独立实施授权 | 在批准之外，另行签发的实施授权记录，明确范围与禁止事项 | 当前 **不存在**；B1/B2/B3 均为 `NOT AUTHORIZED` |

**规则：** 以上四类状态不得互相替代。技术决定不等于项目负责人批准，批准不等于实施授权，实施授权不等于已实现或已验证。

### 0.4 与既有决策材料的关系

本文件是 G0 技术决定的**唯一主决策文件**，承接以下既有材料；既有材料保留历史，不另建冲突主文件：

| 既有材料 | 与本文件的关系 |
|---|---|
| `docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` | 历史草案；其 GD-01~GD-07 建议已由本文件正式化为技术决定；草案不修改为批准记录 |
| `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` | 决策依据与 C-01~C-08 事项来源；本文件按 GD/SCOPE/PD-15 重新编排；该文件已同步标注技术决定状态 |
| `docs/audit/20261207/CONSTRUCTION_G0_FINAL_CONSISTENCY_REPORT_001.md` | 一致性口径来源（G0/G1/G2、452 条测试状态）；历史快照，不重写 |
| `docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` | B1/B2/B3 授权边界与禁止事项来源；已同步技术决定状态 |
| `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` | 第一批 9 表清单与迁移顺序来源；已同步 SCOPE 技术决定状态 |
| `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` | PD/OI 台账来源；已同步 PD-15 技术决定状态，未关闭任何 OI |
| `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | 452 条测试编号与 NOT TESTED 状态来源；本轮不修改执行状态 |

**C-01~C-08 与本文件的对应关系（仅用于追溯，不改变任何签署状态）：**

| 既有编号 | 既有事项 | 本文件对应 | 技术决定状态 |
|---|---|---|---|
| C-01 | Design Gate：PASS / HOLD | GD-07 | `TECHNICAL_DECISION_MADE`：维持 HOLD |
| C-02 | 第一批 9 张核心表 | GD-04 / SCOPE-OPEN-05 | `TECHNICAL_DECISION_MADE`：冻结 9 张 |
| C-03 | `user_roles.supplier_id` | GD-02 / SCOPE-OPEN-01 | `TECHNICAL_DECISION_MADE`：可空列、不建 FK |
| C-04 | `companies` RLS | GD-03 / SCOPE-OPEN-02 | `TECHNICAL_DECISION_MADE`：自读策略 |
| C-05 | `audit_logs.actor_id` FK | SCOPE-OPEN-03 | `TECHNICAL_DECISION_MADE`：可空复合 FK + `SET NULL (actor_id)` |
| C-06 | `idempotency_records` TTL | SCOPE-OPEN-04 | `TECHNICAL_DECISION_MADE`：P0 不清理，P1 前定策略 |
| C-07 | PD-15 库存表项目级 RLS | 第 4 节 PD-15 | `TECHNICAL_DECISION_MADE`：启用项目级 RLS |
| C-08 | 真实 PostgreSQL 测试环境 | GD-05 / GD-06 | 未在本轮作出独立决定；保持 OPEN |

### 0.5 技术负责人正式决定记录（2026-12-07）

| 编号 | 事项 | 技术负责人决定 | 决定状态 | 项目负责人签署 |
|---|---|---|---|---|
| GD-01 | 阶段流程 | 批准方案 A：G0 设计门禁 / G1 独立实施授权 / G2 实施验收 | `TECHNICAL_DECISION_MADE` | 待签署 |
| GD-02 | `user_roles.supplier_id` | 批准方案 A：P0 保留可空列、不建 supplier FK、P3 补 FK | `TECHNICAL_DECISION_MADE` | 待签署 |
| GD-03 | `companies` RLS | 批准方案 A：租户根自读 RLS；`cp_app` 无写权限 | `TECHNICAL_DECISION_MADE` | 待签署 |
| GD-04 | 第一批 9 张表 | 批准冻结 9 张及迁移顺序 | `TECHNICAL_DECISION_MADE` | 待签署 |
| GD-05 | 阶段条件拆分 | 批准 G0/G1/B1/G2 条件拆分；真实 PG 验证不得删除 | `TECHNICAL_DECISION_MADE` | 待签署 |
| GD-06 | B1 测试子集 | **DEFER**：不冻结子集；先完成 452 条测试映射 | `TECHNICAL_DECISION_MADE`（DEFER） | 待签署 |
| GD-07 | Design Gate | **维持 HOLD**；独立 Gate 复核前不得改为 PASS | `TECHNICAL_DECISION_MADE`（HOLD） | 待签署 |
| SCOPE-OPEN-01 | `user_roles.supplier_id` | 批准 P0 保留可空列、不建 FK，P3 补 FK | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-02 | `companies` RLS | 批准自读 RLS；`cp_app` 无写权限 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-03 | `audit_logs.actor_id` | 批准可空复合 FK + `ON DELETE SET NULL (actor_id)` | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-04 | `idempotency_records` TTL | 批准 P0 不自动清理；P1 前定 TTL/归档/清理/保留 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-05 | 第一批 9 表冻结 | 批准冻结 9 张，与 GD-04 完全一致 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| PD-15 | 库存表项目级 RLS | 批准项目级 RLS；不纳入第一批 9 表；不授权库存/调拨实施 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |

---

## 1. 项目当前真实状态

> 本节所有状态均以本轮实际读取的文件、Git 记录和只读查询结果为依据。**文档设计完成不等于代码实现完成；技术决定作出不等于实施完成；历史 P0-A 的 28 项基础设施测试通过，不等于 P0-B 数据库设计测试通过。**

| 项目 | 当前状态 | 本轮核实方式 / 证据 |
|---|---|---|
| P0-A 工程基础设施 | 历史证据为“已完成并测试”：仓库骨架、FastAPI、Next.js、ARQ Worker、PostgreSQL 16、Redis 7、Docker Compose、健康检查、统一错误结构、请求 ID、日志脱敏、本地存储抽象；README 记载 28 个自动化测试（后端 21、Worker 3、前端 4） | 读取 `README.md` §9.1；本轮未重新执行这 28 项测试，状态按历史证据记录 |
| P0-B 数据库设计 | 设计文档已完成多轮修订（R3~R16），但仍需按实际文件核验；设计层修订不等于真实数据库验证 | 读取 04/05/06、R16 报告、测试计划；真实 PG 未执行 |
| P0-B 测试计划 | **452 个唯一测试编号（T-001~T-452）**；历史记录为 **0 执行、0 通过、0 失败、0 跳过、452 NOT TESTED**；本轮复核确认测试计划文件包含 452 个唯一编号，末尾明确“全部 NOT TESTED” | 读取 `P0_B_DESIGN_REVIEW_TEST_PLAN.md`；编号统计唯一值 452；最终统计行明确 0 执行 |
| PostgreSQL 16 真实验证 | **未完成**；本轮未发现任何真实 PG 业务验证证据 | 只读查询真实容器：`public` schema 业务表 0 张；无 `cp_%` 角色；无 `alembic_version` 表 |
| 业务数据库表 | **0 张** | `docker exec construction-postgres psql ... information_schema.tables`：`public` BASE TABLE 计数 = 0 |
| 业务 ORM | **0 个** | `apps/api/app/modules/` 仅 `__init__.py`，无模型文件 |
| Alembic 业务迁移 | **0 个** | `apps/api/alembic/versions/` 仅 `.gitkeep` |
| G0 | **HOLD** | 决策包、下一阶段建议、README、开放问题台账一致记录；本轮技术决定未改变 G0 状态 |
| Design Gate | **HOLD** | 同上；未 PASS |
| B1 | **NOT AUTHORIZED** | 决策包 D.0、下一阶段建议 2.1、README §9.5 |
| B2 | **NOT AUTHORIZED** | 同上 |
| B3 | **NOT AUTHORIZED** | 同上 |
| GitHub Actions | **0 次运行**（`UNVERIFIED / NOT RUN`） | 已登录 GitHub 账号 `bartluo` 后执行 `gh run list -R bartluo/construction -L 10 --json ...`，返回 `[]`；仓库存在 `backend.yml`、`frontend.yml` 两个工作流文件，但无运行记录 |

**当前状态结论：**

- 项目处于“设计基本完成、技术决定已作出、尚未具备完整实施条件”阶段。
- 真实 PostgreSQL 业务表、业务 ORM、Alembic 业务迁移均为 0。
- 452 条测试全部为计划状态，不能作为任何“通过”证据。
- Design Gate / G0 为 HOLD；B1/B2/B3 均未授权；本轮记录技术决定不会改变这些状态。

---

## 2. GD-01 至 GD-07 正式决定

> 每个 GD 项独立成节、独立签署，不得合并批准。所有“项目负责人决定”栏当前均为空。

### GD-01：阶段流程（Gate 审查 / 实施授权 / 实施验收分离）

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-01 |
| 决策主题 | 是否采用 G0 / G1 / G2 分离流程，明确区分 Gate 审查、实施授权、实施验收 |
| 当前问题 | 现有材料仍可能被误读为“Design Gate 通过即可开始编码或数据库实施”。Gate 结论与实施授权若不分離，容易产生无授权 DDL/DML、ORM 或迁移。 |
| 相关文件和证据 | `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` §0.1、§D.0；`docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-01；`docs/audit/20261207/CONSTRUCTION_G0_FINAL_CONSISTENCY_REPORT_001.md` §5 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准方案 A：G0 设计门禁审查、G1 独立实施授权、G2 实施验收。** 明确：G0 PASS 不自动产生实施权限；G1 必须独立签发实施授权；G1 授权不自动覆盖 B2/B3；G2 必须基于真实实施证据验收。 |
| 决定理由 | 将“设计是否完整”与“是否允许实施”拆开，避免 Gate 结论被等同于开发许可；每个阶段都有独立、可追溯的书面记录。 |
| 不采纳决定的潜在后果 | 若采用“Gate PASS 即自动实施”，会出现未授权编码、未冻结测试子集、未确认环境前置就执行 DDL/DML 的风险；若采用单阶段流程，审查、授权与验收无法分离，证据链不可审计。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | G0 设计门禁 / G1 B1 实施授权 / G2 B1 实施验收，三阶段分离 | 增加独立授权与验收记录；边界清晰；可追溯性最强 |
| B | Design Gate PASS 即视为获得 B1 实施权限 | 流程短，但 Gate 与授权合一；无法阻止未经环境确认的 DDL/DML |
| C | 不区分阶段，设计与实施并行 | 设计与实施互相污染；无法判断失败来自设计还是实施 |

---

### GD-02：`supplier_id`（`user_roles.supplier_id`）

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-02 |
| 决策主题 | P0 阶段 `user_roles.supplier_id` 是否保留可空列，以及是否在本阶段建立外键 |
| 当前问题 | P0 不创建 `suppliers` 表，但 `user_roles` 的唯一键设计包含 `supplier_id`；若不先决策，9 表迁移的唯一键列数和 P3 迁移路径无法冻结。 |
| 相关文件和证据 | `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` §2.2、§2.3、§8（SCOPE-OPEN-01）；`docs/engineering/05_DATA_DICTIONARY.md` §3.6.1；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-02；`docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` C-03 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准方案 A：** P0 保留 `user_roles.supplier_id` 可空列；P0 不建立 supplier FK；唯一键保留 `(tenant_id, user_id, role_id, project_id, supplier_id)`；使用 PostgreSQL `NULLS NOT DISTINCT` 语义；P3 完成 `suppliers` 设计后补充 `(tenant_id, supplier_id)` FK。 |
| 决定理由 | 避免为尚不存在的实体建立外键；保持与 05 数据字典唯一键列数一致；P3 可通过新增目标表后补充 FK 平滑演进。 |
| 不采纳决定的潜在后果 | 若 P0 不建列，唯一键需改为 4 列，P3 需新增列并重建唯一键、迁移既有数据；若强行建 FK，则迁移无法执行或必须提前创建 `suppliers`，扩大 P0 范围。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | P0 建可空列、不建 FK；唯一键含 `supplier_id`，`NULLS NOT DISTINCT`；P3 补 FK | 9 表迁移可冻结；P3 需补目标表与 FK；唯一键列数与 05 一致 |
| B | P0 不建列；唯一键改为 4 列；P3 新增列并重建唯一键 | P0 更简单；P3 需要数据迁移与索引重建，存在窗口期风险 |
| C | P0 同时创建 `suppliers` 并建 FK | 超出 P0 范围；依赖 P3 供应商域设计，当前不可行 |

**状态说明：** 本项技术决定**不关闭 SCOPE-OPEN-01**；SCOPE-OPEN-01 仅为“技术决定已作出”，项目负责人签署待定。

---

### GD-03：`companies` RLS

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-03 |
| 决策主题 | `companies` 是否采用租户根自读 RLS 策略，以及 `cp_app` 的写权限边界 |
| 当前问题 | `companies` 是租户根，不能使用普通 `tenant_id` 复合策略；若策略不确定，第一批 9 表 RLS 的首表无法冻结。 |
| 相关文件和证据 | `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` §2.2、§2.3、§8（SCOPE-OPEN-02）；`docs/engineering/04_DATABASE_DESIGN.md` §5；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-03；`docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` C-04 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准方案 A：** `companies` 使用租户根自读 RLS；仅允许当前有效租户读取对应公司行；无有效上下文返回 0 行；跨租户读取返回 0 行；`cp_app` 不具备 `INSERT`、`UPDATE`、`DELETE` 权限；公司主数据仅由受控迁移角色或受控管理员维护。 |
| 决定理由 | 租户根是隔离起点，必须避免 `cp_app` 改写 `companies` 导致租户边界漂移；自读策略与 04 设计一致，且可用真实 PG 做无上下文/跨租户验证。 |
| 不采纳决定的潜在后果 | 若 `cp_app` 可写公司主数据，可能修改租户标识或公司主数据，破坏全部下游 RLS；若完全禁用 RLS，则公司表可能全表可见。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | 自读策略；`id = fn_current_tenant_id()`；`cp_app` 无写权限 | 租户根可读、不可被应用改写；需真实 PG 验证无上下文/跨租户 0 行 |
| B | 使用普通 `tenant_id` 复合策略 | `companies` 无 `tenant_id` 列（自身即租户根），策略不可直接套用；存在设计偏差 |
| C | 不启用 RLS，仅靠应用层过滤 | 缺少数据库第二道防线；跨租户风险不可接受 |

**状态说明：** 本项技术决定**不关闭 SCOPE-OPEN-02**；SCOPE-OPEN-02 必须保留独立决策记录，当前仅为“技术决定已作出”。

---

### GD-04：第一批核心表（9 张）冻结

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-04 |
| 决策主题 | 第一批 P0-B 核心表是否冻结为以下 9 张，并冻结迁移顺序 |
| 当前问题 | 历史审计曾出现 7 张、8 张、9 张口径不一致；若不冻结清单，迁移范围与复合外键目标键无法确定。 |
| 相关文件和证据 | `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` §1、§2.1、§2.2；`docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0、§4；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-04；`README.md` §9.5 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准冻结第一批 9 张表，迁移顺序如下：** 1 `companies`；2 `users`；3 `roles`；4 `permissions`；5 `role_permissions`；6 `project_groups`；7 `projects`；8 `project_teams`；9 `user_roles`。**新增或删除第一批表必须重新进行正式决策。** 第二批 5 张和第三批 3 张保持原范围，不得提前并入。 |
| 决定理由 | 9 张表与 14 Backlog 的 CORE-04（6 张）+ CORE-06（3 张）一致；`project_groups` 是 `projects.group_id` 复合外键的目标表，不能省略；`user_roles` 依赖 `projects`、`project_teams` 与有效任职触发器，必须最后建。 |
| 不采纳决定的潜在后果 | 若按 7/8 张冻结，`projects` 的复合外键缺少目标唯一键，迁移失败；若把审计/事件/编号/幂等表并入第一批，迁移范围与回滚风险扩大。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | 冻结 9 张核心表，按 1~9 顺序迁移 | 复合外键目标键完整；迁移顺序可执行；范围可审计 |
| B | 冻结 8 张（不含 `project_groups`） | `projects.group_id` 复合外键缺少目标表/唯一键，`projects` 无法按 04 设计建表 |
| C | 第一批扩展加入 `audit_logs`、`outbox_events` 等 5 张 | 身份表与事件/审计基础设施耦合，回滚风险增大；与 14 Backlog 分批不一致 |

**状态说明：** 本项技术决定**不关闭 SCOPE-OPEN-05**；项目负责人签署后，才可在决策记录中标记关闭。

---

### GD-05：阶段条件拆分（G0 / G1 / B1 / G2）

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-05 |
| 决策主题 | 是否批准 G0/G1/B1/G2 阶段条件拆分，避免把真实数据库验证不合理地设为 G0 全部工作的前置条件 |
| 当前问题 | B-01~B-11 若全部被理解为“G0 PASS 前必须完成真实环境验证”，会形成循环依赖：角色未创建、扩展未安装、proconfig 未存在，G0 永远无法 PASS。 |
| 相关文件和证据 | `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` §B、§B.1；`docs/audit/20261207/CONSTRUCTION_G0_FINAL_CONSISTENCY_REPORT_001.md` §4；`docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0、§4 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准 G0/G1/B1/G2 阶段条件拆分：** G0：设计完整性、一致性、静态证据和 G0 阻断项审查；G1：确认实施环境、测试范围、备份/回滚、授权边界等实施前置条件；B1：获得单独授权后执行第一批真实数据库实施和验证；G2：基于真实执行证据验收。**真实 PostgreSQL 验证不能被删除，也不能仅因尚未执行就自动认定 G0 不通过。** |
| 决定理由 | 消除循环依赖；让 G0 聚焦设计完整性，让 G1 聚焦授权前确认，让真实实施与验证发生在 B1，并由 G2 验收。原始 G0 规则依据：`CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` §B.1 明确“G0 不要求角色已创建、扩展已安装、proconfig 已存在”；`CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0 将 G0 前置写为“A 类关闭”，真实 PG 验证位于 B1/G2。 |
| 不采纳决定的潜在后果 | 若把全部 B-01~B-11 作为 G0 前置，G0 无法完成并形成循环依赖；若为解耦而删除真实 PG 验证，则角色、pgcrypto、search_path、REVOKE、RLS、fail-closed 均无真实证据；若用真实 PG 0 单独否决 G0，则混淆 G0 与 B1/G2 的职责边界。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | G0 审设计；G1 确认前置；B1 实施与验证；G2 验收 | 消除循环依赖；真实 PG 验证保留在 B1/G2 |
| B | B-01~B-11 全部作为 G0 PASS 前置 | 角色/扩展/函数未实施前无法 G0 PASS，形成死锁 |
| C | 删除真实 PG 验证，仅做静态审查 | 无法证明 RLS、触发器、上下文与权限边界，风险不可接受 |

**边界声明：** 本项只决定阶段条件归属，不改变 B-01~B-11 的具体技术要求；P0-04 仍为 `OPEN / BLOCKED`。

**G0 证据边界：** 当前核对未发现原始 G0 准入规则将真实 PostgreSQL 执行列为 G0 前置条件。原始 G0 前置为 A 类阻断关闭、设计完整性与一致性、B-09a/B-10a/B-11a 静态证据（来源：`CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` §B.1；`CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0）。真实 PG 验证完整保留在 B1/G2，不得删除或降级；真实 PG 0 表、452 条测试 0 执行不能单独构成 G0 不通过的理由。

---

### GD-06：B1 测试子集

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-06 |
| 决策主题 | 是否在本轮冻结 B1 测试子集，或先完成 452 条测试与 B1 范围的映射 |
| 当前问题 | 测试计划共 452 个唯一编号，当前 0 执行、452 NOT TESTED；若直接冻结子集，可能遗漏安全、完整性、租户隔离与权限测试；若要求 B1 执行全部 452 条，则超出 B1 范围。 |
| 相关文件和证据 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`（T-001~T-452，末尾统计 0 执行）；`docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.1；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-06；`docs/audit/20261207/CONSTRUCTION_G0_FINAL_CONSISTENCY_REPORT_001.md` §6 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **决定 DEFER，不冻结测试子集。** 必须先将 452 条测试与第一批 9 张表、B1 安全基线、RLS、复合外键、权限和租户隔离要求进行映射，输出：测试编号、对应对象、测试目标、前置条件、是否属于 B1 必须执行、是否需要真实 PostgreSQL、预期证据。完成映射后另行提交技术审议，不得擅自标记测试通过。 |
| 决定理由 | 当前测试全部未执行，不能把“计划编号”当作“已验证覆盖”；先做覆盖与映射可避免冻结后遗漏，同时保留后续独立审议的控制点。 |
| 不采纳决定的潜在后果 | 若立即冻结，可能遗漏关键安全用例；若要求 B1 执行全部 452 条，会混入 B2/B3/P3 测试，导致 B1 验收范围失控。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（DEFER，2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | DEFER：先完成 452 条测试映射，再另行技术审议 | 覆盖面可先审查；冻结时点后移；B1 范围可控 |
| B | 本轮立即冻结子集 | 决策快，但可能在未核对覆盖的情况下遗漏安全/隔离用例 |
| C | B1 执行全部 452 条 | 超出 B1 范围；混入 B2/B3/P3 测试，验收边界失控 |

**必须明确：** 452 条测试仍然 **0 执行、452 NOT TESTED**，不是执行通过证据；静态设计审查不计为真实 PostgreSQL 测试通过；本项 DEFER 不构成任何测试通过或范围冻结。

---

### GD-07：Design Gate

| 字段 | 内容 |
|---|---|
| 决策编号 | GD-07 |
| 决策主题 | Design Gate 当前应维持 HOLD，还是改为 PASS |
| 当前问题 | 设计已完成多轮修订，但 G0 自身范围仍存在未解决问题：负责人待决事项尚未签署、G0 自身未解决的设计阻断与证据缺口尚未复核、独立技术复核尚未执行。真实 PostgreSQL 0 表、452 条测试 0 执行属于 B1/G2 实施与验收证据，不能单独作为 G0 不通过的理由。 |
| 相关文件和证据 | `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` §C-01、§B.1、§F；`docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` §3.0、§8；`docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md` GD-07；`README.md` §9.3、§9.5 |
| 备选方案（供追溯） | 见下表；不再作为待选项 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **决定维持 HOLD。** 必须明确：不能仅以 B1/G2 的真实 PG 测试尚未执行作为 G0 不通过的充分理由；G0 自身未解决的设计阻断、证据缺口及负责人决策记录仍须复核；在独立 Gate 复核前不得变更为 PASS。 |
| 决定理由 | G0 的职责是设计门禁，不是实施验收；原始 Gate 准入规则（决策包 §B.1、下一阶段建议 §3.0）将 G0 前置限定为 A 类关闭、设计完整性/一致性及静态证据，并明确角色创建、扩展安装、proconfig 属于 B1 实施验收。**同时，B1/G2 的真实 PostgreSQL 验证要求必须完整保留，不得删除或降级。** |
| 不采纳决定的潜在后果 | 若以“真实 PG 0/452 未执行”作为 G0 不通过的唯一理由，会造成 G0 与 B1/G2 循环依赖；若因此直接 PASS 且不完成 G0 自身阻断复核与负责人决策记录，则会把未关闭的设计阻断带入实施；若删除真实 PG 验证，则 B1/G2 失去验收依据。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（HOLD，2026-12-07）** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | 维持 HOLD；理由限定为 G0 范围事项 | 保持现状；不产生实施授权；真实 PG 验证保留在 B1/G2 |
| B | 立即 PASS，但限定仅代表设计层完整 | 可进入 G1；但 G0 自身阻断与负责人决策尚未完成；真实 PG 验证仍需 B1/G2 |
| C | PASS 并同时授权 B1/B2/B3 | 把 Gate 与实施授权混同；违反当前授权边界，不可接受 |
| D | 以“真实 PG 0/452 条未执行”为由否决 G0 | 混淆 G0 与 B1/G2；形成循环依赖；不符合原始 Gate 准入规则 |

**若未来 PASS，必须同时明确：** PASS 仅代表设计层完整/一致/可实施；不自动产生 G1 B1 授权；不授权 B2/B3；不表示 452 条测试已通过；不表示真实 PG 已验证。

---

## 3. SCOPE-OPEN-01 至 SCOPE-OPEN-05

> 以下每项均已由技术负责人作出正式技术决定，状态为 `TECHNICAL_DECISION_MADE`；但项目负责人签署待定，因此**均未 CLOSED**。项目负责人签署后，才可按各自关闭条件更新状态。

### 3.1 SCOPE-OPEN-01：`user_roles.supplier_id`

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未就 P0 是否保留 `supplier_id` 可空列、唯一键列数与 P3 兼容路径作出书面决定。 |
| 设计影响 | 影响 `user_roles` DDL、唯一键列数、P3 新增 `suppliers` 后的 FK 补充与数据迁移。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准 P0 保留 `supplier_id` 可空列，不建 FK，P3 补 FK。** 唯一键保持 `(tenant_id, user_id, role_id, project_id, supplier_id)`，使用 `NULLS NOT DISTINCT`；P3 完成 `suppliers` 设计后补充 `(tenant_id, supplier_id)` FK。 |
| 可选方案（供追溯） | A（技术决定）：P0 可空列 + 无 FK，唯一键含 `supplier_id`（`NULLS NOT DISTINCT`）；B：P0 不建列，唯一键 4 列，P3 新增列并重建；C：P0 同时建 `suppliers` 与 FK（当前不可行）。 |
| 决策栏 | 项目负责人决定：**待填写**；决定理由：**待填写**；决定日期：**待填写**；签署：**待签署** |
| 是否阻塞 B1 | **是**。B1 第一批 9 表包含 `user_roles`，唯一键列数未定则迁移规格无法冻结。 |
| 是否阻塞后续阶段 | **是**。P3 供应商域与 `supplier_id` 数据迁移依赖本决策。 |
| 所需证据 | 项目负责人书面签署；迁移规格与 05 数据字典 §3.6.1 一致；P3 兼容性说明。 |

### 3.2 SCOPE-OPEN-02：`companies` RLS

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未书面确认 `companies` 自读策略与 `cp_app` 写权限边界。 |
| 设计影响 | 影响租户根可见性、第一批 9 表 RLS 首表策略、公司主数据写入边界。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准 companies 自读 RLS，`cp_app` 无写权限。** 仅允许当前有效租户读取对应公司行；无有效上下文返回 0 行；跨租户读取返回 0 行；`cp_app` 不具备 `INSERT`、`UPDATE`、`DELETE` 权限；公司主数据仅由受控迁移角色或受控管理员维护。 |
| 可选方案（供追溯） | A（技术决定）：自读策略 + `cp_app` 无写权；B：普通 `tenant_id` 复合策略（不适用租户根）；C：不启用 RLS（不可接受）。 |
| 决策栏 | 项目负责人决定：**待填写**；决定理由：**待填写**；决定日期：**待填写**；签署：**待签署** |
| 是否阻塞 B1 | **是**。第一批 9 表 RLS 需要先确定 `companies` 策略。 |
| 是否阻塞后续阶段 | **是**。公司主数据写入、租户切换与全部下游 RLS 依赖租户根边界。 |
| 所需证据 | 策略文本；真实 PG 无上下文/同租户/跨租户测试；`cp_app` 写权限拒绝证据。 |

### 3.3 SCOPE-OPEN-03：`audit_logs.actor_id`

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未确认 `audit_logs.actor_id` 是否增加可空复合外键，以及系统操作与用户删除时的行为。 |
| 设计影响 | 影响审计写入、用户删除策略、审计记录可追溯性与不可变性。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准可空复合外键：** `(tenant_id, actor_id) → users(tenant_id, id)`，采用 `ON DELETE SET NULL (actor_id)`。必须明确：`tenant_id` 保持 `NOT NULL`；`actor_id` 允许 `NULL`；系统操作允许 `actor_id = NULL`；用户被删除时仅 `actor_id` 置 NULL，`tenant_id` 不变，审计记录保留，**不允许级联删除审计记录**。真实 PostgreSQL 16 测试必须验证该行为。 |
| 可选方案（供追溯） | A（技术决定）：可空复合 FK + `ON DELETE SET NULL (actor_id)`；B：可空复合 FK + `ON DELETE RESTRICT`，禁止删除被引用用户；C：不建 FK，仅应用层校验；D：强制非空 FK + 级联删除（会删除审计记录，不可接受）。 |
| 决策栏 | 项目负责人决定：**待填写**；决定理由：**待填写**；决定日期：**待填写**；签署：**待签署** |
| 是否阻塞 B1 | **否**。`audit_logs` 属于第二批（B2），不进入 B1 第一批 9 表。 |
| 是否阻塞后续阶段 | **是**。B2 审计模块与用户删除策略依赖本决策。 |
| 所需证据 | 04 FK 清单与 `audit_logs` 迁移规格；真实 PostgreSQL 16 测试：(1) 删除被引用用户后审计行保留、`actor_id` 为 NULL、`tenant_id` 不变；(2) 系统操作 `actor_id = NULL` 插入成功；(3) 跨租户 actor 被拒绝；(4) 审计记录 UPDATE/DELETE 仍被拒。 |

**状态说明：** SCOPE-OPEN-03 继续保持“技术决定已作出、项目负责人签署待定”状态，**非 CLOSED**。

### 3.4 SCOPE-OPEN-04：`idempotency_records` TTL

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未确定 TTL 天数、归档与清理方案。 |
| 设计影响 | 影响幂等重放窗口、表增长、清理任务与 B2 幂等实现。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准：P0 不自动清理幂等记录；P1 前确定 TTL；P1 前确定归档、清理和保留策略；在生产清理机制启用之前必须完成相关验证。** |
| 可选方案（供追溯） | A（技术决定）：P0 不清理，P1 前定 TTL/归档/清理/保留；B：P0 直接设定 30/90 天 TTL 并自动清理；C：不设 TTL、不清理（长期表膨胀）。 |
| 决策栏 | 项目负责人决定：**待填写**；决定理由：**待填写**；决定日期：**待填写**；签署：**待签署** |
| 是否阻塞 B1 | **否**。`idempotency_records` 属于第二批（B2），不进入 B1 第一批 9 表。 |
| 是否阻塞后续阶段 | **是**。B2 幂等实现与 P1 前清理策略依赖本决策。 |
| 所需证据 | TTL/归档/清理/保留方案；清理任务设计；真实 PG 清理测试与重放窗口验证。 |

### 3.5 SCOPE-OPEN-05：第一批 9 张表冻结

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未书面冻结第一批 9 张表及迁移顺序。 |
| 设计影响 | 影响 B1 迁移范围、复合外键目标唯一键、范围矩阵版本冻结。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准冻结第一批 9 张核心表，名单与 GD-04 完全一致：** `companies`、`users`、`roles`、`permissions`、`role_permissions`、`project_groups`、`projects`、`project_teams`、`user_roles`。**不得出现不同文件中的表名、数量和顺序不一致。** |
| 可选方案（供追溯） | A（技术决定）：冻结 9 张；B：冻结 8 张（缺 `project_groups`，外键不可执行）；C：扩展第一批（混入 B2 表，范围失控）。 |
| 决策栏 | 项目负责人决定：**待填写**；决定理由：**待填写**；决定日期：**待填写**；签署：**待签署** |
| 是否阻塞 B1 | **是**。范围未冻结则 B1 迁移无法启动。 |
| 是否阻塞后续阶段 | **是**。第二批/第三批的边界与迁移顺序依赖第一批冻结结果。 |
| 所需证据 | 项目负责人签署的 9 表清单；范围矩阵版本冻结记录；迁移顺序确认。 |

**统一说明：** SCOPE-OPEN-01~05 当前全部为 **技术决定已作出（`TECHNICAL_DECISION_MADE`）、项目负责人签署待定、非 CLOSED**；本文件未关闭任何一项，也未将其描述为已实施或已验证。

---

## 4. PD-15 独立决策：库存表项目级 RLS

| 字段 | 内容 |
|---|---|
| 决策编号 | PD-15 |
| 决策主题 | `stock_moves` / `stock_batches` 是否启用项目级 RLS，以及不变量触发器是否改为受控 `SECURITY DEFINER` |
| 当前问题 | 不启用则同租户跨项目缺少数据库第二道防线；启用但不调整触发器则跨项目调拨可能因 RLS 可见性被误拒。 |
| 相关文件和证据 | `docs/engineering/P0_B_OPEN_DECISIONS.md` PD-15（原始 OPEN 记录）；`docs/engineering/04_DATABASE_DESIGN.md` §6.6.4；`docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` P0-05；`docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` C-07 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准库存表采用项目级 RLS。** 要求：租户与项目双重归属约束；库存不属于第一批 9 张表；不授权库存或调拨实施；库存相关代码和数据库对象实施前必须完成独立设计及测试审查。若启用 RLS，三个不变量函数改为 `owner = cp_migration` 的受控 `SECURITY DEFINER`（固定 `search_path`、`REVOKE PUBLIC EXECUTE`、仅做结构化不变量校验）。 |
| 决定理由 | 项目级 RLS 提供数据库第二道防线；调拨涉及跨项目可见性，必须用受控 DEFINER 函数完成不变量校验，避免误拒或越权。 |
| 不采纳决定的潜在后果 | 不启用：同租户跨项目库存/流水缺少数据库级隔离；启用但不改触发器：跨项目调拨被 RLS 误拒；在未决策前实施库存函数：后续更换模型会造成返工与数据风险。 |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）；项目负责人签署待定；非 CLOSED** |
| 项目负责人决定 | **待填写** |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |
| 是否阻塞 B1 第一批 9 表 | **否**。PD-15 不阻塞第一批 9 张核心表的设计冻结与 B1 迁移范围。 |
| 是否阻塞后续阶段 | **是**。阻塞任何库存表、库存调拨、库存不变量函数的实施；对应 P3 库存/调拨。 |
| 所需证据 | 项目负责人签署的决策记录；库存 RLS/触发器 SQL；跨项目调拨与同租户隔离的真实 PG 测试；函数 `proconfig` 与 EXECUTE 权限核验。 |

**状态说明：** PD-15 当前为“技术决定已作出、项目负责人签署待定”，**非 CLOSED**。PD-15 与 SCOPE-OPEN 项相互独立，不因 GD-04 或 SCOPE-OPEN-05 的技术决定而自动关闭或自动授权实施。

---

## 5. 其他历史决策与约束（保持原状态）

> 本节只记录已核实的历史决定与当前约束，不改变任何批准状态，不代替项目负责人作出新决定。

| 编号/事项 | 当前状态 | 证据 |
|---|---|---|
| AUDIT-D1：`cp_audit_ro` 数据访问模型 | **APPROVED：方案 A**（租户/项目范围内审计只读） | `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`；`docs/audit/20261207/CONSTRUCTION_OWNER_DECISION_AUDIT_001.md` §3 |
| `cp_audit_ro` 当前属性 | **无 BYPASSRLS**；仅 `SELECT`；RLS 限 tenant/project；无有效上下文 fail-closed；不得作为跨租户导出账号或共享 API/Worker 账号 | `docs/engineering/04_DATABASE_DESIGN.md` §5；`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` |
| 未来独立实施授权时的角色属性 | 必须明确设置 **NOBYPASSRLS**；严禁 **BYPASSRLS**；本约束不构成当前实施授权 | `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` |
| 方案 B：跨租户特权审计导出 | **NOT APPROVED / DEFERRED** | 同上；AUDIT-D1 决策 |
| AUDIT-D4：是否进入实现 | **IMPLEMENTATION BLOCKED**；设计批准不等于实施授权；不创建角色/表，不执行 DDL/DML | `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`；`docs/audit/20261207/CONSTRUCTION_OWNER_DECISION_AUDIT_001.md` |
| PD-06 | **OPEN**（部分冲正是否允许数量与金额分离） | `docs/engineering/P0_B_OPEN_DECISIONS.md` |
| PD-11 | **OPEN**（跨项目调拨审批权限层级） | 同上 |
| PD-12 | **OPEN**（跨项目调拨价值/成本转移口径） | 同上 |
| PD-13 | **OPEN**（目标批次创建与成本继承） | 同上 |
| PD-14 | **OPEN**（同一冲正请求内重复引用同一原事实） | 同上 |
| PD-16 | **OPEN**（单侧成员修改本端端点） | 同上 |
| PD-17 | **OPEN**（表头 `executed` 推进时机） | 同上 |
| PD-18 | **OPEN**（取消已回填 fact 的冲正明细） | 同上 |
| PD-19 | **OPEN**（跨项目调拨单侧执行） | 同上 |
| PD-01~05、PD-07~10 | 按开放问题台账保持 **OPEN**；本文件不改变其状态 | `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` §6.3 |
| PD-15 | 本文件记录技术决定（项目级 RLS）；项目负责人签署待定；**非 CLOSED** | 本文件第 4 节；`docs/engineering/P0_B_OPEN_DECISIONS.md` 原始 OPEN 记录保留 |
| OI-01~OI-15 | 全部保持 **OPEN**；本轮未关闭任何一项 | `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` §6；`docs/engineering/16_OPEN_ISSUES.md` |
| T-451 / T-452 | 均 **NOT TESTED**；T-451 为方案 A 必测（A~E 子场景）；T-452 为方案 B 条件测试，方案 B 未批准 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`；`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` |

**禁止事项：** 不得因本文件记录技术决定而改变上述任何批准状态；不得将“技术决定已作出”表述为“已批准实施”；不得将“设计已决定”表述为“实施已完成或已验证”。

---

## 6. 项目负责人签署区

> 以下签署栏全部留空。**不得代替项目负责人填写；不得使用虚构姓名、虚构签名或虚构日期。**

### 6.1 逐项签署汇总表（用于跟踪，不替代各节独立决定栏）

| 编号 | 事项 | 技术负责人决定（2026-12-07） | 项目负责人决定 | 决定类型（APPROVE / REJECT / DEFER / REQUEST REVISION） | 决定理由 | 决定日期 | 项目负责人签署 |
|---|---|---|---|---|---|---|---|
| GD-01 | G0/G1/G2 阶段分离 | 批准 A：G0/G1/G2 分离；G0 PASS 不自动授权 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-02 | `user_roles.supplier_id` | 批准 A：P0 可空列、不建 FK、P3 补 FK | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-03 | `companies` RLS | 批准 A：自读策略、`cp_app` 无写权 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-04 | 第一批 9 张表 | 冻结 9 张及迁移顺序；增删须重新决策 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-05 | 阶段条件拆分 | 批准 G0/G1/B1/G2 条件拆分；真实 PG 验证不得删除 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-06 | B1 测试子集 | **DEFER**：不冻结；先完成 452 条测试映射 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-07 | Design Gate | **维持 HOLD**；独立 Gate 复核前不得 PASS | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-01 | `user_roles.supplier_id` | P0 可空列、不建 FK、P3 补 FK；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-02 | `companies` RLS | 自读 RLS；`cp_app` 无写权；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-03 | `audit_logs.actor_id` | 可空复合 FK；`ON DELETE SET NULL (actor_id)`；`tenant_id` NOT NULL；系统操作 NULL；不级联删除审计；需真实 PG16 验证；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-04 | `idempotency_records` TTL | P0 不自动清理；P1 前定 TTL/归档/清理/保留；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-05 | 第一批 9 表冻结 | 冻结 9 张，与 GD-04 完全一致；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| PD-15 | 库存表项目级 RLS | 启用项目级 RLS；不纳入 B1 9 表；不授权库存/调拨实施；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |

### 6.2 签署规则

1. 每项必须独立填写“决定类型 + 决定理由 + 决定日期 + 签署”，不得只勾选方案。
2. `DEFER` 或 `REQUEST REVISION` 视为未批准，对应事项继续保持 OPEN/HOLD。
3. 任何批准只对该编号事项生效，不得外推为其他 GD/SCOPE/PD 项的批准。
4. 本签署区不得由编制人、技术审查人或 AI 代签。
5. 技术负责人已作出的决定不因项目负责人尚未签署而失效或回退；但未签署前不得标记为项目负责人批准，也不得据此开展实施。

---

## 7. 状态管理规则

> 本节明确 2026-12-07 技术决定记录后的状态口径。

1. **四类状态必须区分：** 技术负责人技术决定（`TECHNICAL_DECISION_MADE`）、项目负责人签署状态、设计 Gate 状态、实施授权状态，四者不得互相替代。
2. **技术决定记录：** GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 已记录为 `TECHNICAL_DECISION_MADE`；这不等于项目负责人批准。
3. **项目负责人签署：** 全部签署栏保持“待填写/待签署”；技术决定不得被描述为已签署、已批准或已生效。
4. **SCOPE 状态：** SCOPE-OPEN-01~05 已具备“技术决定已作出”条件（相关文档已同步、引用一致、未发现遗留冲突），但**均未 CLOSED**；CLOSED 必须等待项目负责人签署并满足各自关闭条件。
5. **PD-15：** 技术决定已作出，项目负责人签署待定，**非 CLOSED**；不因 GD-04/SCOPE-OPEN-05 的技术决定而自动关闭。
6. **GD-06：** 保持 **DEFER**；测试子集未冻结；452 条测试仍为 0 执行、452 NOT TESTED；不得擅自标记测试通过。
7. **GD-07：** 保持 **HOLD**；不得仅以 B1/G2 真实 PG 测试尚未执行作为 G0 不通过的理由；G0 自身未解决的设计阻断、证据缺口及负责人决策记录仍须复核；独立 Gate 复核前不得改为 PASS。
8. **Design Gate：** 仍为 **HOLD**；技术决定记录、文件提交或推送均不解除 HOLD。
9. **实施授权：** B1/B2/B3 仍为 **NOT AUTHORIZED**；任何技术决定、签署或 Gate 复核都不得被解释为实施授权；实施授权必须独立签发。
10. **已决定 ≠ 已实施/已验证：** 任何技术方案获批或决定，不代表其代码、ORM、Alembic 迁移、数据库表、角色、RLS 或函数已经创建或验证。
11. **未决定项保持原状：** 未被本轮明确决定的 PD（PD-01~05、PD-06~14、PD-16~19）与 OI-01~OI-15 全部保持原状态，不得自动关闭。
12. **冲突处理：** 若发现源文件之间或决策之间存在冲突，记录为 OPEN，不自行推断、不擅自补齐。
13. **逐项生效：** 项目负责人签署必须逐项进行；GD-01~GD-07 不得整体自动批准，SCOPE 项不得因关联 GD 项而自动关闭，PD-15 必须独立处理。

---

## 8. 质量自检清单

| # | 检查项 | 结果 |
|---|---|---|
| 1 | 决策编号完整性检查 | 通过（实际统计：GD=7、SCOPE=5、PD-15=1） |
| 2 | GD-01~GD-07 全部存在且决定准确 | 通过（7/7，逐项记录 `TECHNICAL_DECISION_MADE`） |
| 3 | SCOPE-OPEN-01~05 全部存在且决定准确 | 通过（5/5，均为技术决定已作出、非 CLOSED） |
| 4 | PD-15 独立记录 | 通过（第 4 节独立成节，项目级 RLS） |
| 5 | 每项均有技术负责人决定和负责人待签署栏 | 通过（逐项表格 + 第 6 节汇总） |
| 6 | 9 张第一批表名单、数量、顺序一致 | 通过（GD-04、SCOPE-OPEN-05、范围矩阵、下一阶段建议均为同一 9 表顺序） |
| 7 | 复合 FK 删除行为完全一致 | 通过（本文件与决策包、范围矩阵均为 `(tenant_id, actor_id) → users(tenant_id, id)` + `ON DELETE SET NULL (actor_id)`；`tenant_id` NOT NULL；不级联删除审计） |
| 8 | G0/G1/B1/G2 阶段边界完全一致 | 通过（本文件、决策包 §B.1、下一阶段建议 §3.0 同口径） |
| 9 | 452 条测试仍不得标记为通过 | 通过（0 执行、452 NOT TESTED，未改为通过） |
| 10 | GD-06 保持 DEFER | 通过（未冻结子集，要求先完成映射） |
| 11 | GD-07 保持 HOLD | 通过（未改为 PASS） |
| 12 | 所有未决定 PD/OI 保持原状态 | 通过（PD-15 外全部 PD 与原状态一致；OI-01~15 全部 OPEN） |
| 13 | 项目负责人签署状态真实保留 | 通过（全部待填写/待签署，无虚构签名或日期） |
| 14 | 无任何代码或数据库修改 | 通过（本轮仅文档修改；`git status` 变更见交付报告） |
| 15 | 文档引用、表格、Markdown 格式检查 | 通过（实际执行结果见交付报告；未执行项标注 NOT RUN） |

---

## 9. 边界声明

- 本文件仅用于 G0 技术决定记录与决策审议，属于文档与证据材料。
- 本轮未修改任何业务源代码、ORM 模型、Alembic 迁移、数据库表、数据库角色、RLS 策略、Docker/生产配置或部署配置。
- 本轮未执行任何 DDL/DML，未创建数据库表，未修改数据库角色或权限。
- 本轮未启动 B1/B2/B3 实施任务。
- 本轮未把任何 OPEN、HOLD、NOT AUTHORIZED 自动改为 CLOSED、PASS、AUTHORIZED。
- 本轮未伪造项目负责人审批、签名或日期。
- Design Gate 仍为 **HOLD**；G0 仍为 **HOLD**；B1/B2/B3 仍为 **NOT AUTHORIZED**。
- 452 条测试仍为 **0 执行、452 NOT TESTED**；真实 PostgreSQL 业务表仍为 **0 张**。
- 技术决定已作出不代表任何代码或数据库对象已经实现；所有实现与验证均需等待独立 Gate 复核与实施授权。

---

## 10. 待独立复核事项（本轮不自行结论）

1. **独立技术负责人复核尚未执行。** 本文件提交后，由独立技术负责人（ChatGPT）读取远程仓库并给出复核结论；本轮不代替该复核。
2. **项目负责人签署未完成。** 全部 GD/SCOPE/PD-15 仍待项目负责人逐项签署；当前没有任何项目负责人正式批准。
3. **Design Gate 仍为 HOLD。** G0 自身未解决的设计阻断、证据缺口及负责人决策记录仍须复核；B1/G2 的真实 PG 测试尚未执行不能单独作为 G0 不通过的理由。
4. **GD-06 保持 DEFER。** 452 条测试与第一批 9 表、B1 安全基线、RLS、复合外键、权限和租户隔离的映射尚未产出。
5. **真实 PostgreSQL 验证仍为 0**（业务表 0、ORM 0、迁移 0、452 条测试 0 执行、GitHub Actions 0 次运行）。该状态属于 **B1/G2 实施与验收证据**；本文件完整保留真实 PG 验证要求，未删除、未降级。
6. **PD-15 已作出技术决定但未签署、未关闭；** PD-01~05、PD-06~14、PD-16~19 等业务决策仍为 OPEN，本文件未替项目负责人作出决定。
7. **C-08 真实 PostgreSQL 测试环境未在本轮单独决定**，保持 OPEN；其方案仍待后续 G1 前置确认。

---

**文件结束。文件状态：`TECHNICAL_DECISION_MADE — PROJECT OWNER SIGNATURE PENDING`。**
