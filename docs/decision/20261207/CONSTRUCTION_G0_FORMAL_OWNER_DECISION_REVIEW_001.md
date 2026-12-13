# Construction G0 正式负责人决策审议包（001）

> **本文件是技术决定的正式记录，同时是“部分负责人决定记录”，也是“签署凭证待补的决策记录”，但不是正式签章文件，也不是实施记录。** 技术负责人已于 2026-12-07 对 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`）。
>
> **项目负责人决定状态（分项，不得统一表述）：** D-01、D-10、D-11（含 SCOPE-OPEN-01、SCOPE-OPEN-02、SCOPE-OPEN-05 与 PD-15）、D-12 已于 **2026-12-13 会话中由项目负责人明确批准**，记录见 §2A.9.5、§2A.11、§3、第 4 节与 §6.1；上述各项的**签署凭证仍为 `PENDING`（待补），不等于已完成正式签章**。GD-01~GD-03、GD-05~GD-07、SCOPE-OPEN-03、SCOPE-OPEN-04、D-02~D-09、D-13 等尚未决定的项，其负责人决定、理由、日期与签署栏**继续保持 `待填写`/`待签署`**。
>
> 技术决定不等于项目负责人批准，项目负责人批准不等于实施授权，不等于已实现或已验证；本文件中的任何批准记录均**不构成** DDL、ORM、数据库实施或 B1/B2/B3 授权。
>
> **2026-12-14 治理纠偏（`B1-GOVERNANCE-CORRECTION-001`）：** 此前 §2A.12 曾将 B1 与 ORM/Alembic、DDL/DML 标为 `AUTHORIZED`，其依据（`docs/decision/20261213/B1_IMPLEMENTATION_AUTHORIZATION_001.md` 所记"会话授权"）**无法核实**。现统一恢复为：**B1/B2/B3 = `NOT AUTHORIZED`；ORM/Alembic、DDL/DML = `NOT AUTHORIZED`；GD-06 = `DEFER`；GD-07 = `HOLD`；G0/Design Gate = `HOLD`**。此前已在提交 `ed1937d` 中执行数据库实施，属"实施已执行、授权未核实"，作为技术证据保留但**不代表授权、验收或可部署**。用户要求加快开发不构成数据库实施授权。

---

## 0. 文件控制信息

| 字段 | 内容 |
|---|---|
| 文件编号 | G0-DECISION-REVIEW-001 |
| 文件版本 | v2.4（v2.3 + 2026-12-14 B1 治理纠偏：B1/ORM/Alembic/DDL/DML 恢复 `NOT AUTHORIZED`，GD-06 `DEFER`、GD-07 `HOLD`、G0 `HOLD` 全篇统一） |
| 编制日期 | 2026-12-07 |
| 本轮审议材料更新日期 | 2026-12-12 |
| 负责人决策记录落库日期 | 2026-12-13（D-01、D-10、D-11、D-12；签署凭证 PENDING） |
| 最近纠偏日期 | 2026-12-14（`B1-GOVERNANCE-CORRECTION-001`：授权证据纠偏 + 实施冻结） |
| 技术决定记录日期 | 2026-12-07 |
| 对应项目 | Construction（工程建设项目管理系统） |
| 对应审议阶段 | G0 / Design Gate Review（当前为 HOLD） |
| 基线 HEAD SHA | `08e9266a70f35b44a8b86f6c2741c292db7a956d` |
| 目标分支 | `main` |
| 编制人角色 | 文档编制与证据核对（AI 辅助编制，不代表项目负责人或技术负责人签署） |
| 技术审查人角色 | 项目技术负责人（已作出 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 技术决定） |
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）** |
| 独立技术复核结论 | **待复核**（本轮记录技术决定，不代替独立复核） |
| 项目负责人签署 | **部分已决定（2026-12-13），签署凭证全部 `PENDING`**：D-01、D-10、D-11（SCOPE-OPEN-01/02/05、PD-15）、D-12 已获明确批准但未取得签署凭证；其余项仍 `待签署`（见第 6 节） |
| 生效日期 | **未生效**（无任何签署凭证；生效日期待正式签章后另行记录，本文件不预填） |
| 文件状态 | **TECHNICAL_DECISION_MADE — PARTIAL OWNER DECISION RECORDED（D-01/D-10/D-11/D-12）— OWNER SIGNATURE PENDING — B1/B2/B3 & ORM/Alembic/DDL/DML NOT AUTHORIZED（2026-12-14 纠偏）** |

**状态声明：** 本文件已记录技术负责人正式技术决定，并已记录项目负责人于 2026-12-13 会话中对 D-01、D-10、D-11、D-12 的明确批准（含 SCOPE-OPEN-01、SCOPE-OPEN-02、SCOPE-OPEN-05 与 PD-15 的逐项批准）；上述批准均**未取得签署凭证（`PENDING`）**，不得视为正式签章完成，其余事项仍未取得项目负责人批准。本文件仍未取得独立技术负责人复核结论，不构成 Design Gate PASS，不构成 B1/B2/B3 实施授权，不构成任何数据库实施许可。任何技术方案获批或负责人批准，不代表其代码或数据库对象已经实现或验证。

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

**本轮负责人决策包更新基线记录（2026-12-12）：** 任务编号为 `CONSTRUCTION-GD06-OWNER-DECISION-PACKAGE-UPDATE-001`；本轮起始基线为 `1892966978f37e4037779b545985e8ec2c43971c`（当前 HEAD 与 `origin/main` 一致，父提交 `22447e72bdf5d84b865d290e2f7cce464b12ce45`，提交信息 `docs(audit): close GD06 H16 final result validation`）。该基线仅用于本轮负责人决策包更新的起点记录，**不覆盖**上方 0.1 表中的历史基线 `08e9266a70f35b44a8b86f6c2741c292db7a956d`。

**本轮材料补正基线记录（2026-12-12）：** 任务编号为 `CONSTRUCTION-GD06-OWNER-DECISION-PACK-MATERIAL-CORRECTION-001`；本轮起始基线为 `5522a4c2e74e3aba76efd9cf795a42ee8ed7df49`（与 `origin/main` 一致，父提交 `bd750e69c451a97daa0713b09f77ad58323cd3bf`，提交信息 `docs(audit): add GD06 owner decision pre-signature audit 001`）。本轮依据签署前独立审计报告 `docs/audit/20261212/GD06_OWNER_DECISION_PRE_SIGNATURE_AUDIT_001.md`（结论 CONDITIONAL PASS）仅对本文件作材料补正（F-01~F-05）；该补正不改变任何技术决定、签署状态、授权状态与测试状态，也**不覆盖**上方任何历史基线。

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
| 9 | `docs/audit/20261212/GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` | `1892966` | 读取；GD-06 候选范围独立审议总报告，含 H16 最终结果闭环；作为审议证据保留 |
| 10 | `docs/audit/20261212/GD06_B1_27_YES_TESTS_REVIEW_001.md` | `52f6046` | 读取；27 条 YES 逐条审议与 21/3/3 分类 |
| 11 | `docs/audit/20261212/GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` | `8c0cedf` | 读取；8 条 REVIEW 逐条处置与 T-451/T-452 状态 |
| 12 | `docs/audit/20261212/GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` | `8c0cedf` | 读取；第一批 9 表 DIRECT 覆盖缺口与 SHARED/REFERENCE 边界 |
| 13 | `docs/audit/20261212/GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` | `2950283` | 读取；36 条主矩阵、7 条 PROPOSED_SPLIT、T-013 内部子项 |
| 14 | `docs/audit/20261212/GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md` | `52f6046` | 读取；D-01~D-13 负责人审议清单，负责人栏空白 |
| 15 | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py` | `1892966` | 读取；FIX-004 静态校验器，含 H16 磁盘后置核验 |
| 16 | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1_result.json` | `1892966` | 读取；FIX-004 真实执行结果：PASS=58、FAIL=0、exit_code=0 |
| 17 | `docs/audit/20261207/tools/gd06_tests_mapped_004.json` | `eee59a3` | 读取；004 映射源数据，本轮不修改 |
| 18 | `docs/engineering/04_DATABASE_DESIGN.md` | `1da1c49` | 读取；§6.5 涉及 `project_teams.role_id` 复合外键 |
| 19 | `docs/engineering/05_DATA_DICTIONARY.md` | `15cbfea` | 读取；§3.6 未列 `project_teams.role_id`，冲突继续作为阻断 |

### 0.3 状态必须严格区分

| 状态 | 含义 | 本文件中的体现 |
|---|---|---|
| 1. 技术负责人技术决定 | 技术负责人对技术方案作出正式决定，记录为 `TECHNICAL_DECISION_MADE` | 各 GD/SCOPE/PD-15 的“技术负责人决定”栏 |
| 2. 项目负责人待审议 | 材料已提交，项目负责人尚未作出决定 | 尚未决定的项（GD-01~GD-03、GD-05~GD-07、SCOPE-OPEN-03、SCOPE-OPEN-04、D-02~D-09、D-13）的“项目负责人决定”栏仍为 `待填写` |
| 3. 项目负责人正式批准 | 项目负责人逐项书面决定并签署 | D-01、D-10、D-11、D-12 已于 2026-12-13 明确批准，但**签署凭证 `PENDING`**；正式签章尚未完成，故其签署状态仍记 `PENDING`/`待签署` |
| 4. 获得独立实施授权 | 在批准之外，另行签发的实施授权记录，明确范围与禁止事项 | 当前 **不存在**；B1/B2/B3 均为 `NOT AUTHORIZED` |

**规则：** 以上四类状态不得互相替代。技术决定不等于项目负责人批准，批准不等于实施授权，实施授权不等于已实现或已验证；批准内容已记录但签署凭证待补，不等于已完成签署。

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
| GD-06 | B1 测试子集 | **DEFER**：不冻结子集；先完成 452 条测试映射（映射已于 2026-12-12 完成；负责人仍待逐项审议 D-01~D-13） | `TECHNICAL_DECISION_MADE`（DEFER） | 待签署 |
| GD-07 | Design Gate | **维持 HOLD**；独立 Gate 复核前不得改为 PASS | `TECHNICAL_DECISION_MADE`（HOLD） | 待签署 |
| SCOPE-OPEN-01 | `user_roles.supplier_id` | 批准 P0 保留可空列、不建 FK，P3 补 FK | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-02 | `companies` RLS | 批准自读 RLS；`cp_app` 无写权限 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-03 | `audit_logs.actor_id` | 批准可空复合 FK + `ON DELETE SET NULL (actor_id)` | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-04 | `idempotency_records` TTL | 批准 P0 不自动清理；P1 前定 TTL/归档/清理/保留 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| SCOPE-OPEN-05 | 第一批 9 表冻结 | 批准冻结 9 张，与 GD-04 完全一致 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |
| PD-15 | 库存表项目级 RLS | 批准项目级 RLS；不纳入第一批 9 表；不授权库存/调拨实施 | `TECHNICAL_DECISION_MADE`；非 CLOSED | 待签署 |

> **时点说明（2026-12-13）：** 本表记录的是 **2026-12-07 技术决定**，其中“项目负责人签署＝待签署”为该时点事实。2026-12-13 项目负责人已在会话中明确批准 SCOPE-OPEN-01、SCOPE-OPEN-02、SCOPE-OPEN-05 与 PD-15（以及 D-01、D-10、D-12），**签署凭证仍为 `PENDING`**，各项均**非 CLOSED**；GD-02、GD-03、GD-04、SCOPE-OPEN-03、SCOPE-OPEN-04 等项目负责人决定仍 `待填写`。D-11 对 SCOPE-OPEN-01/02/05 的逐项批准不构成 GD-06 完成，也不关闭任何其他 SCOPE-OPEN 项。**冻结边界限定：** 表中 GD-04 与 SCOPE-OPEN-05 的“批准冻结 9 张”在 2026-12-13 后按负责人有条件批准解释为**仅冻结名称、数量与迁移顺序**，不冻结字段、主键、外键、索引、触发器与约束细节，并排除 `project_teams.role_id` 与 FK-05（详见 §2 GD-04“实际冻结边界”与 §3.5）。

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

> **2026-12-14 只读复核补注（`B1-GOVERNANCE-CORRECTION-001`）：** 上表"PostgreSQL 16 真实验证 / 业务数据库表 / 业务 ORM / Alembic 业务迁移 / GitHub Actions"各行记录的是 **2026-12-07 本轮快照**，作为历史事实保留不改写。此后提交 `ed1937d` 已在授权依据**未核实**的情况下执行了 B1 实施：`public` 出现九张业务表与 `alembic_version=b1_0001_core`、`cp_app/cp_worker/cp_migration` 三个角色，CI Run `49130013231` 已成功。**这些实施事实不改变 B1/B2/B3 = `NOT AUTHORIZED` 的状态**，属于"实施已执行、授权未核实、暂不验收、不可部署"。详见 `docs/reports/B1_GOVERNANCE_CORRECTION_001_REPORT.md`。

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

**状态说明：** 本项技术决定**不关闭 SCOPE-OPEN-01**；SCOPE-OPEN-01 仅为“技术决定已作出”。**2026-12-13 更新**：项目负责人已批准，签署凭证 `PENDING`，仍未 CLOSED。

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
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）**（历史技术决定，原文保留，不作改写） |
| 实际冻结边界（2026-12-13 限定） | 负责人对 SCOPE-OPEN-05 的有条件批准已限定本项实际冻结范围：**仅冻结首批 9 张表的名称、数量与迁移顺序**；**不冻结**字段、主键、外键、索引、触发器及约束细节；明确排除 `project_teams.role_id` 与 FK-05；有效成员关系校验机制须独立审议。本项技术决定**不得**被解释为已批准全部字段、外键或约束细节。 |
| 项目负责人决定 | **待填写**（GD-04 自身未经项目负责人逐项决定；SCOPE-OPEN-05 的有条件批准见 §3.5，不等同于 GD-04 批准，也不构成实施授权） |
| 决定理由 | **待填写** |
| 决定日期 | **待填写** |
| 签署状态 | **待签署（未生效）** |

| 方案 | 内容 | 技术影响 |
|---|---|---|
| A（技术决定） | 冻结 9 张核心表，按 1~9 顺序迁移 | 复合外键目标键完整；迁移顺序可执行；范围可审计 |
| B | 冻结 8 张（不含 `project_groups`） | `projects.group_id` 复合外键缺少目标表/唯一键，`projects` 无法按 04 设计建表 |
| C | 第一批扩展加入 `audit_logs`、`outbox_events` 等 5 张 | 身份表与事件/审计基础设施耦合，回滚风险增大；与 14 Backlog 分批不一致 |

**状态说明：** 本项技术决定**不关闭 SCOPE-OPEN-05**。2026-12-13 项目负责人对 SCOPE-OPEN-05 作出**有条件批准**，把实际冻结边界限定为“首批 9 张表的名称、数量与迁移顺序”，字段、主键、外键、索引、触发器与约束细节均**未冻结**，并明确排除 `project_teams.role_id` 与 FK-05；SCOPE-OPEN-05 当前为“负责人有条件批准、**签署凭证 PENDING**、尚未 CLOSED”。GD-04 自身负责人决定栏仍为 `待填写`；签署凭证补齐并满足各自关闭条件后，才可在决策记录中标记关闭。上述批准不构成 DDL、ORM 或数据库实施授权。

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
| A（技术决定，2026-12-07 历史记录） | DEFER：先完成 452 条测试映射，再另行技术审议（映射已于 2026-12-12 完成；452 条仍全部 NOT TESTED，映射完成不等于测试执行完成） | 覆盖面可先审查；冻结时点后移；B1 范围可控 |
| B | 本轮立即冻结子集 | 决策快，但可能在未核对覆盖的情况下遗漏安全/隔离用例 |
| C | B1 执行全部 452 条 | 超出 B1 范围；混入 B2/B3/P3 测试，验收边界失控 |

**必须明确：** 452 条测试仍然 **0 执行、452 NOT TESTED**，不是执行通过证据；静态设计审查不计为真实 PostgreSQL 测试通过；本项 DEFER 不构成任何测试通过或范围冻结。

**本轮进展补充（2026-12-12，技术审议材料；非负责人批准）：** 452 条测试映射已完成；GD-06 B1 候选范围审议材料已完成；FIX-004 已完成独立技术复核；项目负责人尚未对 D-01~D-13 逐项作出决定。GD-06 当前仍为 **DEFER**，B1 测试子集尚未正式冻结。上述结果只表示候选范围技术审议材料完成，**不得表述为项目负责人批准、Design Gate PASS 或 B1 授权**。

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

## 2A. GD-06-B1：B1 候选测试范围正式负责人审议

> 本节为 2026-12-12 新增的负责人审议材料，保留原 GD-06 的 `DEFER` 技术决定。本节只整理已完成的技术审议结果，供项目负责人逐项审议 D-01~D-13；不重新审计 452 条测试，不启动 B1，不冻结 B1 测试子集。所有技术建议均来自现有审议文件；**技术审议通过不得表述为项目负责人批准**。

### 2A.1 审议背景与证据边界

| 项 | 内容 |
|---|---|
| 任务编号 | `CONSTRUCTION-GD06-OWNER-DECISION-PACKAGE-UPDATE-001` |
| 本轮起始基线 | `1892966978f37e4037779b545985e8ec2c43971c`（当前 HEAD 与 `origin/main` 一致；父提交 `22447e72bdf5d84b865d290e2f7cce464b12ce45`） |
| 原 GD-06 技术决定 | 保持 **DEFER**；该历史决定未被本轮覆盖 |
| 当前进展 | 452 条测试映射已完成；B1 候选范围审议材料已完成；FIX-004 独立技术复核已完成 |
| 负责人状态 | 项目负责人尚未对 D-01~D-13 逐项作出决定；全部决定栏与签署栏保持 `待填写` |
| 实施边界 | B1 测试子集尚未正式冻结；B1/B2/B3、ORM/Alembic、DDL/DML 均仍为 `NOT AUTHORIZED` |
| 证据文件保护 | 候选审议原文件作为审议证据保留，不随意覆盖；004 JSON 与原始 452 条测试计划未修改 |
| 文件地位 | 本节并入唯一主决策文件，不另建竞争性主决策文件 |

> **时点说明（2026-12-13）：** 上表为 2026-12-12 轮次记录。项目负责人已于 2026-12-13 在会话中明确批准 D-01、D-10、D-11、D-12（签署凭证 PENDING，见 2A.9.5 与 2A.11），其余项仍 `待填写`/`待签署`；GD-06 仍为 `DEFER`，未冻结 B1 子集。

### 2A.2 452 条映射结果

| 项 | 结果 | 证据 |
|---|---|---|
| 原始测试总数 | 452 | `docs/audit/20261212/GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §2；`docs/audit/20261207/tools/gd06_tests_mapped_004.json` |
| B1 映射分类 | YES=27、REVIEW=8、NO=417 | 同上 |
| 执行状态 | 452 条全部 `NOT TESTED`；0 执行、0 通过、0 失败、0 跳过 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`；004 映射源数据 |
| 映射工作 | 已完成；但不等同于测试执行完成或 B1 授权 | `GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §2、§7 |

### 2A.3 27 条 YES 的建议分类

| 建议分类 | 数量 | 说明 |
|---|---:|---|
| `PROPOSED_MUST` | 21 | T-001、T-003、T-004、T-005、T-009、T-010、T-011、T-012、T-025、T-027、T-404、T-405、T-406、T-407、T-408、T-410、T-411、T-412、T-413、T-449、T-450；为真实 PostgreSQL 测试候选，须等待范围接受与后续 G1 授权 |
| `PROPOSED_CONDITIONAL` | 3 | T-026、T-251、T-398；各自前置条件见 2A.3.1，不得自动升级为 MUST |
| `PROPOSED_SPLIT` | 3 | T-013、T-014、T-399；仅为 27 条 YES 口径，不得与 36 条主矩阵的 7 条拆分混用 |

**2A.3.1 条件候选前置条件**

| 编号 | 前置条件 | 证据 |
|---|---|---|
| T-026 | 先解决 `project_teams.role_id` 数据字典与数据库设计冲突 | `GD06_B1_27_YES_TESTS_REVIEW_001.md`；`GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` |
| T-251 | 先确认 B1 静态门禁边界并拆出第一批 9 表子集 | `GD06_B1_27_YES_TESTS_REVIEW_001.md`；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` |
| T-398 | 先确认 R13/R15 静态门禁边界 | `GD06_B1_27_YES_TESTS_REVIEW_001.md`；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` |

证据：`docs/audit/20261212/GD06_B1_27_YES_TESTS_REVIEW_001.md` §1、§2；`docs/audit/20261212/GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1。

### 2A.4 36 条主矩阵拆分口径

| 项 | 结果 |
|---|---|
| 主矩阵记录数 | 36 条 |
| `PROPOSED_SPLIT` | 7 条 |
| 7 条编号 | T-013、T-014、T-399、T-409、T-416、T-417、T-418 |
| 归属分布 | 3 条属于 YES（T-013、T-014、T-399）；4 条属于 REVIEW（T-409、T-416、T-417、T-418） |
| 口径要求 | 36 条主矩阵 `PROPOSED_SPLIT=7` 与 27 条 YES `PROPOSED_SPLIT=3` 是两套统计，不得混为一谈 |

证据：`docs/audit/20261212/GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1 统计说明。

### 2A.5 T-013 拆分说明

| 内部子项 | 性质 | 边界 |
|---|---|---|
| T-013-STATIC | DDL 静态核验与设计文档一致性检查 | 不连接 PostgreSQL；不得宣称空库建表成功；不得冒充真实 PG 测试 |
| T-013-PG | PostgreSQL 16 隔离空库真实建表验证 | 必须等待 B1 与数据库实施授权；本轮未创建数据库、未执行 DDL、未连接真实数据库 |

两者仅为内部审议子项标识，**不是新增正式测试编号**，不计入 452 条或 27 条统计；正式编号 T-013 仍按 `PROPOSED_SPLIT` 审议。证据：`GD06_B1_27_YES_TESTS_REVIEW_001.md` T-013；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1、§1.1。

### 2A.6 8 条 REVIEW 处置摘要

| 编号 | 处置建议 | 摘要 |
|---|---|---|
| T-006 | `PROPOSED_REMOVE` | P1 WBS 对象，无独立 B1 断言；不进入当前 B1 必须范围 |
| T-409 | `PROPOSED_SPLIT` | B1 fail-closed 由 T-405/T-406 覆盖；P3 调拨函数断言留后续阶段 |
| T-414 | `PROPOSED_REMOVE` | P3 函数 `fn_transfer_has_completed_execution`，需 P3 实施与授权后测试 |
| T-415 | `PROPOSED_REMOVE` | P3 `REVOKE PUBLIC` EXECUTE 负向测试，当前无独立执行对象 |
| T-416 | `PROPOSED_SPLIT` | B1 上下文由 T-404/T-408 覆盖；真实 EXISTS 留 P3 |
| T-417 | `PROPOSED_SPLIT` | B1 保留项目 scope 真实性；剩余 P3 调拨断言留 P3 |
| T-418 | `PROPOSED_SPLIT` | B1 保留上下文来源唯一性与伪 GUC 无效；TR1/EX1 留 P3 |
| T-451 | `PROPOSED_REVIEW` | AUDIT-01 方案 A 对应测试待审议（方案 A 设计已批准，但 T-451 的 B1 范围未定）；不自动升为 YES，不改变 AUDIT-D1 方案 A 已批准、方案 B 未批准的状态 |

证据：`docs/audit/20261212/GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` §1、T-451；`docs/audit/20261212/GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §3。

### 2A.7 第一批 9 表 DIRECT 覆盖缺口

**口径要求：** DIRECT / SHARED / REFERENCE 不得混淆；共享安全机制或静态 FK 证据不得升级为逐表 DIRECT 覆盖。

| 分类 | 表 | 缺口摘要 |
|---|---|---|
| DIRECT=0 | companies | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制（RLS 通用用例）或静态核验；需新增自读 RLS 等逐表直接测试设计 |
| DIRECT=0 | users | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制或静态核验；需新增逐表直接测试设计 |
| DIRECT=0 | roles | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制或静态核验；需新增逐表直接测试设计 |
| DIRECT=0 | permissions | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制或静态核验；需新增逐表直接测试设计 |
| DIRECT=0 | role_permissions | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制或静态核验；需新增逐表直接测试设计 |
| DIRECT=0 | project_groups | 无 DIRECT 证据；现有覆盖仅来自 SHARED 安全机制或静态核验；需新增逐表直接测试设计 |
| 部分 DIRECT | projects | 仅有生成列相关 DIRECT（T-014 拆分后 B1 子项），复合外键、唯一键等仍缺直接证据 |
| 部分 DIRECT | project_teams | 有任职历史/撤权相关 DIRECT（T-025、T-026 条件项），但 `role_id` 冲突影响可执行定义，复合外键等仍缺直接证据 |
| 部分 DIRECT | user_roles | 有 scope/任职相关 DIRECT（T-026 条件项、T-027），但五列 `NULLS NOT DISTINCT` 唯一键、项目级 RLS 等仍缺直接证据 |

**统计口径：** 第一批 9 表中 **6 张 `DIRECT=0`**（companies、users、roles、permissions、role_permissions、project_groups），**3 张为部分 DIRECT**（projects、project_teams、user_roles）；每行只对应一张表，逐表标注，不再以合并方式标注“部分 DIRECT（3 张）”。`DIRECT`、`SHARED`、`REFERENCE`、`STATIC` 四类证据类型相互独立，不得合并计数、不得互相替代。

新增测试须另行编号、设计和审查，不得篡改原 452 条测试。证据：`docs/audit/20261212/GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` §1、§2；`GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §3。

### 2A.8 T-451 与 T-452 状态（含 AUDIT-D1 决策边界）

| 编号 | 当前状态 | 边界 |
|---|---|---|
| AUDIT-D1（历史设计决定） | **已批准：方案 A**（`cp_audit_ro` 在租户/项目范围内审计只读，无 `BYPASSRLS`，无有效上下文 fail-closed） | 该批准的对象是**角色访问控制设计方案 A 本身**；不包含任何 B1 测试范围决定，也不构成实施授权 |
| AUDIT-D1 方案 B | **NOT APPROVED / DEFERRED**（跨租户特权审计导出） | 未批准；不得以候选审议结果改变其批准状态；未来如需采用必须重新进行独立决策 |
| T-451 | AUDIT-01 方案 A 对应测试，**待审议候选**（B1 候选范围未定） | T-451 是否纳入 B1 测试候选范围，是**另一项独立决定**；T-451 不因方案 A 已批准而自动获得 YES；A~E 子场景须逐项审议 |
| T-452 | AUDIT-01 方案 B 对应测试，**未批准** | 不进入当前 B1 必须范围；未来如需采用必须重新进行独立决策 |

**必须区分（F-02 语义澄清）：**

1. AUDIT-D1 已批准的是**角色访问控制设计方案 A**；这是历史设计决定，不是测试范围决定。
2. 方案 B **未批准**，且保持未批准状态。
3. T-451 是否纳入 B1 测试候选范围，是**独立于 AUDIT-D1 的另一项决定**，须由 D-07 单独审议。
4. T-451 **不得**因方案 A 已批准而自动获得 YES；方案 A 的设计批准只说明 T-451 所测对象的设计方向成立，不说明该测试属于 B1。
5. D-07 只审议**测试范围**（T-451 是否进入 B1 候选、A~E 子场景如何处理），**不重新审议** AUDIT-D1 已批准的设计决定；不得借 D-07 变更或推翻 AUDIT-D1。

证据：`GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` T-451、T-452；`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`（方案 A 已批准、方案 B NOT APPROVED）；本文件第 5 节历史决策。

### 2A.9 `project_teams.role_id` 字段/外键冲突与离项撤权机制（两个不同问题）

本节严格区分两个互不相同的议题，二者不得混为一谈，也不得互相替代：

- **问题一：字段与复合外键的定义冲突** —— `project_teams.role_id` 在 04 与 05/06 中的定义不一致，属表结构一致性问题。
- **问题二：离项撤权机制** —— 由 `project_teams.left_at` 置位触发 `trg_pt_leave_revoke`，将对应项目角色的 `user_roles.revoked_at` 置为当前时间。该机制由 05 §3.6.1 与 06 §2 第 4 条定义，**与 `project_teams.role_id` 无关**。

**2A.9.1 问题一：字段与复合外键定义冲突**

**证据对照（04 / 05 / 06 三份文档实际内容）：**

| 文档 | 位置 | 实际内容 | 结论 |
|---|---|---|---|
| 04 数据库设计 | §6.5 复合外键清单 | `project_teams (tenant_id, role_id) → roles (tenant_id, id)`，目标唯一键 `UNIQUE (tenant_id, id)` | 04 认定该列存在 |
| 04 数据库设计 | §6.5 FK 结论表 FK-05 | `project_teams(tenant_id,role_id)→roles`，NULL 语义 `NOT NULL`，结论 **DESIGN_PASS** | 04 已判定该外键通过设计审查 |
| 05 数据字典 | §3.6 字段清单 | `tenant_id、project_id、user_id、joined_at、left_at NULL、is_owner boolean` | **缺少 `role_id`** |
| 05 数据字典 | §3.6 外键清单 | 仅 `(tenant_id, project_id)→projects`、`(tenant_id, user_id)→users` | **无 roles 外键** |
| 05 数据字典 | §3.6 生命周期 | 离项保留历史（`left_at` 非空），不删除；对应项目角色的 `user_roles` 由撤销流程终止（见 06） | 离项不删除任职历史 |
| 05 数据字典 | §3.6.1 有效成员约束 | 项目角色行必须存在 `(tenant_id, project_id, user_id)` 且 `left_at IS NULL` 的 `project_teams` 有效任职；`left_at` 由 NULL→非空时触发 `trg_pt_leave_revoke`，将该用户该项目下未撤销的项目角色 `revoked_at` 置为当前时间（角色立即失效） | 撤权机制为触发器，操作对象是 `user_roles.revoked_at` |
| 06 RBAC 权限矩阵 | §2 职责划分 | `project_teams` = 项目任职/成员关系权威；`user_roles` = 角色授权；项目角色行的 `(tenant_id, user_id, project_id)` 必须存在于 `project_teams` | 任职与授权职责分离 |
| 06 RBAC 权限矩阵 | §2 权威规则 4 | 用户离开项目：`project_teams.left_at` 置非空，同时终止该项目下全部项目角色（`user_roles.revoked_at` 置当前时间，历史保留） | 离项撤权通过 `user_roles.revoked_at` 承担 |
| 测试计划 | `T-26` 原始断言 | “left_at 置位后项目角色立即失效（触发器）” | T-026 的原始断言指向触发器撤权，未涉及 `role_id` |

**冲突性质：** 04 将 `role_id` 作为 `project_teams` 的 `NOT NULL` 复合外键并判定 DESIGN_PASS；05 的字段清单与外键清单均不含该列；06 的职责划分与离项撤权语义均不需要该列。三者不可同时为真。该冲突是**表结构与 DDL 定稿问题**，不是撤权机制问题。

**2A.9.2 问题二：离项撤权机制（独立于 `role_id`，本轮不改变）**

| 环节 | 既有设计（05 §3.6.1、06 §2 第 4 条、测试计划 `T-26`） |
|---|---|
| 触发条件 | `project_teams.left_at` 由 NULL 变为非空（离项） |
| 执行者 | 数据库触发器 `trg_pt_leave_revoke`（数据库层强制，不只依赖 API 层） |
| 作用对象 | 该用户该项目下**未撤销**的项目角色行 `user_roles.revoked_at` 置为当前时间 |
| 效果 | 项目角色立即失效；`user_roles` 行保留（历史授权保留）；`project_teams` 历史记录保留 |
| 与 `role_id` 的关系 | **无**。撤权不读取、不依赖、不写入 `project_teams.role_id` |
| 与 `trg_user_roles_active_membership` 的关系 | 后者在 INSERT/UPDATE 时校验有效任职存在；前者在离项时撤销授权，二者为不同触发器、不同职责 |

**结论：** T-026 的撤权机制由 05 §3.6.1 与 06 §2 第 4 条定义，`project_teams.role_id` **不是**撤权机制，也不存在“撤权由 `role_id` 或 `revoked_at` 二选一”的设计问题。`role_id` 冲突影响的是 `project_teams` 表结构与第一批 9 表 DDL 能否定稿，进而影响 T-026 的真实 PostgreSQL 执行前置条件；T-026 是否保持条件候选，应以**整体设计一致性**与**真实 PG 执行前置条件**为依据，而不是以撤权机制的选择为依据。

**2A.9.3 影响分析**

1. **对第一批 9 表 DDL 定稿的影响：** `project_teams` 属于 SCOPE-OPEN-05 冻结的第一批 9 表；字段清单（05）与外键清单（04）不一致，DDL 无法定稿。若按 05 建表，FK-05 因源列不存在而无法创建，04 的 DESIGN_PASS 结论失去支撑。
2. **对 T-013-STATIC 的影响：** 其“设计文档一致性”核验目标在 04 与 05 不一致时自相矛盾，静态核验无法给出单一结论。
3. **对 T-026 的影响：** 撤权机制本身**不受影响**（见 2A.9.2，由 05 §3.6.1 与 06 §2 第 4 条定义，经 `trg_pt_leave_revoke` 置 `user_roles.revoked_at`）。受影响的是 `project_teams` 表结构与 DDL 定稿：真实 PostgreSQL 执行 T-026 需要可确定的 `project_teams` 表结构，因此其执行前置条件受 `role_id` 冲突阻断。T-026 是否保留条件候选，以整体设计一致性与真实 PG 执行前置条件为依据，不得把撤权机制描述为 `role_id` 与 `revoked_at` 的二选一。
4. **对第一批 9 表 DIRECT 测试设计的影响：** 缺口报告 §2 对 `project_teams` 的建议 DIRECT 断言假设复合外键指向 projects、users、roles；该假设受本冲突影响，新增 DIRECT 测试设计在方向未定前不得定稿。T-025（有效任职唯一性）不直接依赖 `role_id`，但仍须与最终字段清单保持一致。
5. **文档统一要求：** 需同时统一 04 §6.5 复合外键清单与 FK 结论表、05 §3.6 字段与外键清单、06 §2 职责划分与一致性规则，并同步更新缺口报告对应断言；任何单份文档的单独修改都会制造新的不一致。

**2A.9.4 两个独立设计选择（供负责人审议，均未获批）**

| 方案 | 内容 | 必须同步的事项与后果 | 可行性判断 |
|---|---|---|---|
| 方案 A | **删除** 04 §6.5 的 `project_teams (tenant_id, role_id) → roles` 行及 FK 结论表中的 FK-05，使 04 与现有 05 §3.6（无 `role_id`）和 06 §2（任职与授权分离）的职责模型一致 | ① 需**撤销 FK-05 当前的 `DESIGN_PASS` 结论**并记录撤销理由；② 需重新核对 04 §6.5 复合外键清单与 FK 结论表；③ 需重新核对第一批 9 表 DIRECT 覆盖矩阵（含缺口报告对 `project_teams` 的断言）；④ 任职-角色一致性仍由 06 §2 规则 3（`trg_user_roles_active_membership` + 复合外键）保证 | 与 05、06 现状一致，无需改变现有 RBAC 模型；但仍需负责人批准后才可实施，**不代表项目负责人已经批准** |
| 方案 B | **保留** `role_id`：在 05 §3.6 补充 `role_id` 字段与 `(tenant_id, role_id)→roles(tenant_id, id)` 外键 | 05 增加字段和外键**还不够**：必须同时明确 `project_teams` 与 `user_roles` 的角色基数关系、离项后历史记录与 `role_id` 的保留语义、与 `user_roles.revoked_at` 的一致性规则，并重新评估 FK-05 的 `NOT NULL` 约束与 `DESIGN_PASS` 结论 | **需要补充设计论证**。现有材料不足以证明方案 B 完整可行，不得宣称方案 B 已经完整可实施 |

**方案 B 尚未解决的设计问题（现有材料不足以判断，全部标记为待补充设计证据）：**

| # | 问题 | 现有材料情况 | 当前标记 |
|---|---|---|---|
| 1 | 一个成员是否允许在同一项目同时拥有多个角色？ | 05 §3.6.1 规定 `user_roles` 唯一键含 `role_id`，即授权层允许同一用户在同一项目存在多条不同角色的授权行；但 `project_teams` 是否允许同一有效任职对应多个角色，现有材料**未作规定** | 待补充设计证据 |
| 2 | 若允许多个角色，一个 `project_teams.role_id` 如何与多条 `user_roles` 记录对应？ | 无一对一映射规则；单值列无法表达多角色集合 | 待补充设计证据 |
| 3 | 若只允许一个角色，是否会改变现有 RBAC 模型？ | 会与 05 §3.6.1 的唯一键口径冲突，属模型变更，须设计修订与负责人决定 | 待补充设计证据（且属设计变更） |
| 4 | 离项后 `project_teams` 历史记录保留，`role_id` 是否继续保留？ | 05 §3.6 只规定离项保留历史记录，未规定 `role_id` 的历史语义 | 待补充设计证据 |
| 5 | `user_roles.revoked_at` 如何与 `project_teams` 历史字段保持一致？ | 现有机制为触发器置 `revoked_at`；若 `role_id` 参与，历史行与新撤销行的对应规则未定义 | 待补充设计证据 |
| 6 | 方案 B 是否需要改变 FK-05 的 NULL 语义？ | FK-05 当前为 `NOT NULL`；若允许“任职但暂无角色”，则需变更 NULL 语义；现有材料未说明 | 待补充设计论证 |
| 7 | 方案 B 是否会引入新的数据一致性或迁移问题？ | 历史 `project_teams` 行的 `role_id` 回填、单列与多授权行的映射、与 `trg_pt_leave_revoke` 职责边界均未定义 | 待补充设计论证 |

**必须明确：**

- 方案 A 与方案 B **均尚未获得本轮新的负责人批准**，二者都只是待审议的设计选择；本轮未选择 A 或 B。
- 方案 A 与方案 B 均涉及设计文档修订，**本轮不得修改任何设计文档**（04、05、06 及缺口报告保持原样）。
- 本轮不得把任一技术建议表述为负责人决定，也不得把方案 B 描述为已经完整可行；方案 B 的 7 项未决问题须先补齐设计证据。
- 方案选择属于 **D-10** 的负责人决定范围；**D-04** 中 T-026 的**整体设计一致性与 DDL 前置条件**依赖 D-10 的字段与外键方向决定，但其**撤权机制**不依赖 D-10（见 2A.13）。

**本轮边界：** 不自行增加字段、不删除外键、不修改数据库设计；该冲突继续作为 Design Gate 前的设计阻断项。

证据：`GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §3、§4 B-05；`GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` §2；`docs/engineering/04_DATABASE_DESIGN.md` §6.5（复合外键清单、FK-05 结论行）；`docs/engineering/05_DATA_DICTIONARY.md` §3.6、§3.6.1；`docs/engineering/06_RBAC_PERMISSION_MATRIX.md` §2；`docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` `T-26` 原始断言。

**2A.9.5 负责人决策记录（2026-12-13）**

| 项 | 内容 |
|---|---|
| 议题 | D-10 `project_teams.role_id` 字段与 FK-05 冲突 |
| 负责人最终选择 | **方案 A（批准）** |
| 批准内容 | ① 移除 `project_teams.role_id`；② 撤销 FK-05 原 `DESIGN_PASS`；③ 保留 `user_roles` 作为角色授权关系；④ 有效成员关系校验机制必须独立审议；⑤ T-026 继续保持 `CONDITIONAL`；⑥ 本决策不构成 DDL、ORM 或数据库实施授权 |
| 决策理由 | 与 05 §3.6 现有字段清单（无 `role_id`）及 06 §2 任职/授权分离模型一致；避免 05 §3.6、§10 内部矛盾；负责人于本轮对话中明确批准方案 A，要求按上述六项同步文档 |
| 批准来源 | 项目负责人在本轮对话中逐项明确批准（非技术建议转写） |
| 负责人确认日期 | 2026-12-13 |
| 签署凭证 | **PENDING**（无签名/电子签章、无凭证编号、无审批流水号；不得视为已完成签署） |
| 方案 B 状态 | **未获批**；七项论证缺口保留（见 2A.9.4 表），不因方案 A 获批而消除或视为已解决 |
| 已落实的文档同步 | 04 §6.5 删除该外键行并撤销 FK-05（保留 `REMOVED` 审计行，编号不复用；有效复合外键 58→57）；05 §3.6 明确无 `role_id`、§3.6.1 触发器降级为设计意图、§10 引用方修正；06 §2 表说明与规则 3 修正 |
| 仍未改变 | GD-06 `DEFER`、GD-07 `HOLD`、G0/Design Gate `HOLD`、B1/B2/B3 与 ORM/Alembic、DDL/DML 全部 `NOT AUTHORIZED`；T-026 仍 `CONDITIONAL` |

> 上文 2A.9.4 及"必须明确"各条描述的是 **2026-12-07 当时状态**（方案 A/B 均未获批），作为历史记录保留；当前状态以本节为准。方案 A 获批**不代表**有效成员关系校验机制已决定，该机制仍须独立审议。

### 2A.10 FIX-004 独立复核证据



| 项 | 值 / 结论 |
|---|---|
| 校验器 | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py` |
| 结果 JSON | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1_result.json` |
| 执行命令 | `python docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py` |
| 执行时间 | `2026-12-12T17:56:03+08:00` |
| 实际结果 | `exit_code=0`；`PASS=58`；`FAIL=0`；`checks=58`；`failures=[]` |
| 结果闭环 | H16 校验最终结果磁盘后置核验，确认 A1~G5 与 H1~H16 完整，拒绝旧 56 项口径 |
| 证据基线字段 | `scope_review_baseline=8c0cedfa32e5646784c03399a41467a3659113d1`；`fix_task=GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-002`；`fix_task_base=52f604639163606cfd279099bd40511ee4a49f26`；`previous_baseline=eee59a313d9349b961f30689f963fd741aa58535`。这些是候选审议证据内部字段，不覆盖本文件历史基线或本轮基线 |
| 边界 | 静态校验 58 PASS 只证明文件、编号、分类、状态和审议材料一致；**不代表真实 PostgreSQL 测试通过，不代表 Design Gate PASS，不代表 B1 授权** |

### 2A.11 D-01~D-13 逐项负责人决策表

> 下表“技术建议”和“备选决定”仅供项目负责人审议。**D-01、D-10、D-11、D-12 已于 2026-12-13 由项目负责人在会话中明确批准**（签署凭证 PENDING）；其余各项（D-02～D-09、D-13）的“项目负责人决定、决定类型、决定理由（负责人）、决定日期、项目负责人签署”栏仍为 `待填写`，编制人、技术负责人与 AI 均不得代填或代签。

| 决策编号 | 决策主题 | 技术建议 | 备选决定 | 决策理由（技术） | 相关证据文件 | 项目负责人决定 | 决定类型 | 决定理由（负责人） | 决定日期 | 项目负责人签署 | 当前签署状态 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| D-01 | 是否接受候选范围分类 | 接受 27 条 YES 的审议分类：`PROPOSED_MUST=21`、`PROPOSED_CONDITIONAL=3`、`PROPOSED_SPLIT=3`；明确仅为候选范围分类建议，不等于 B1 授权 | 可要求调整分类、补充证据或退回技术复审；不得由编制人代选 | 统一 27 条 YES 的候选范围口径，保留负责人独立决定权 | `GD06_B1_27_YES_TESTS_REVIEW_001.md` §2；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1 | **批准**：接受 21/3/3 分类（`PROPOSED_MUST=21`、`PROPOSED_CONDITIONAL=3`、`PROPOSED_SPLIT=3`）作为候选范围决策基线，不代表实施授权 | **批准（候选范围分类）** | **负责人于 2026-12-13 会话中明确批准接受 21/3/3 分类** | **2026-12-13** | **PENDING（签署凭证待补）** | 已批准（签署凭证 PENDING，非已签署完成） |
| D-02 | B1 真实 PostgreSQL 必须执行候选 | 审议 21 条候选：T-001、T-003、T-004、T-005、T-009、T-010、T-011、T-012、T-025、T-027、T-404、T-405、T-406、T-407、T-408、T-410、T-411、T-412、T-413、T-449、T-450；只有项目负责人接受范围且后续 G1 授权完成后才能执行 | 可缩减、暂缓或要求补充前置证据；不得自动授权执行 | 21 条为真实 PG 候选范围，执行仍受 G1 独立授权约束 | `GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1；`GD06_B1_27_YES_TESTS_REVIEW_001.md` | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-03 | T-013-STATIC 静态检查候选 | 接受 T-013-STATIC 作为内部静态检查子项；不增加正式测试编号、不计入 452 条、不宣称空库建表成功、不将静态结果冒充真实 PG 测试 | 可拒绝该静态子项或要求另行设计；不得把静态结果升格为 PG PASS | 区分静态 DDL/文档核验与真实空库建表，防止证据性质混淆 | `GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1、§1.1；`GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §6 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-04 | 条件候选 | 审议 T-026、T-251、T-398 的条件候选处理，并保留各自前置条件；不得自动升级为 MUST。**T-026 的离项撤权机制已由 05 §3.6.1（`trg_pt_leave_revoke` 将 `user_roles.revoked_at` 置为当前时间）与 06 §2 第 4 条定义，`project_teams.role_id` 不是撤权机制，撤权机制不因 `role_id` 冲突而改变；受影响的是 T-026 的真实 PG 执行前置条件——`project_teams` 表结构与第一批 9 表 DDL 定稿，该定稿依赖 D-10 的字段与外键方向决定。T-251、T-398 的原有前置条件与 `role_id` 冲突无关，保持原状。** | 可要求补充条件、降级或退回复审；不得跳过前置条件直接纳入必须范围；不得把 T-026 的撤权机制表述为 `role_id` 与 `revoked_at` 二选一 | T-026 撤权机制已有明确设计（触发器），其待解问题是整体设计一致性与 DDL 定稿前置，方向待 D-10 决定；T-251/T-398 前置条件不受 `role_id` 冲突影响 | `GD06_B1_27_YES_TESTS_REVIEW_001.md` §1；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1；本文件 2A.9.2、2A.13；05 §3.6.1、06 §2 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-05 | 跨阶段测试拆分 | 审议 T-013 静态与真实 PG 拆分、T-014 的 projects 与 P1 WBS 引用拆分、T-399 的 B1 目标唯一键与 P3 例外拆分、T-409/T-416/T-417/T-418 的 B1 上下文断言与 P3 调拨断言拆分；不得擅自改变正式测试编号 | 可要求调整拆分边界或退回技术复审；不得合并跨阶段断言 | 防止 P1/P3 对象或断言提前进入 B1，保持正式编号稳定 | `GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` §1；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1、§1.1 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-06 | 排除项 | 审议 T-006、T-414、T-415、T-452 不进入当前 B1 必须范围；T-452 方案 B 未批准状态必须保持 | 可要求补充排除理由或另行决策；不得在未批准状态下纳入 B1 | 上述项依赖 P1/P3 对象或未被批准的方案 B，当前不具备 B1 必须执行条件 | `GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` §1；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-07 | T-451 AUDIT-01 方案 A | 审议 T-451 作为方案 A 的 B1 候选范围，保持待审议；**AUDIT-D1 已批准的是设计方案 A 本身，方案 B 未批准；T-451 是否纳入 B1 候选范围是独立决定，不因方案 A 已批准而自动获得 YES；本项只审议测试范围，不重新审议 AUDIT-D1 已批准的设计决定**。A 跨租户隔离：tenant A 审计上下文读取 tenant B 数据应 0 行。B 同租户跨项目隔离：tenant A/project P1 读取 P2 数据应 0 行。C 无有效上下文：`cp_audit_ro` 无有效上下文应 0 行且 fail-closed。D 写权限隔离：INSERT/UPDATE/DELETE 被拒，SQLSTATE `42501`。E 合法项目读取：有效 tenant/project 上下文读取本项目数据应允许 | 可要求调整 A~E 子场景、暂缓或退回复审；不得自动升 YES；不得借本项变更 AUDIT-D1 设计批准 | 方案 A 设计已获历史批准，但 T-451 的 B1 候选范围仍需负责人逐项确认，两者不得混同 | `GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` T-451；`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`；本文件 2A.8、第 5 节 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-08 | T-452 AUDIT-01 方案 B | 保持方案 B 未批准；不进入当前 B1 必须范围；未来如需采用必须重新独立决策 | 只能由负责人另行发起独立决策；本轮不得纳入 | 方案 B 未获批准，不得以候选审议结果改变其批准状态 | `GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` T-452；004 矩阵；本文件第 5 节 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-09 | 第一批 9 表 DIRECT 覆盖补测 | 审议新增逐表直接测试设计：六张 DIRECT=0 表为 companies、users、roles、permissions、role_permissions、project_groups；三张部分 DIRECT 表为 projects、project_teams、user_roles；新增测试另行编号、设计和审查，不篡改原 452 条测试 | 可要求补充缺口清单、调整设计或退回复审；不得把 SHARED/REFERENCE 当作 DIRECT | 共享机制不等于逐表直接覆盖，核心不变量需 DIRECT 证据 | `GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` §1、§2；`GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §3 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |
| D-10 | `project_teams.role_id` 字段/外键冲突与设计方向 | 审议字段与外键一致性冲突：04 §6.5 将 `project_teams(tenant_id, role_id)→roles` 定为 `NOT NULL` 复合外键（FK-05，结论 DESIGN_PASS）；05 §3.6 字段清单与外键清单均无 `role_id`；06 §2 以 `project_teams` 负责任职、`user_roles` 负责授权，离项撤权由 `trg_pt_leave_revoke` 置 `user_roles.revoked_at`。**该冲突是表结构与 DDL 定稿问题，不是撤权机制问题**；影响第一批 9 表 DDL 定稿、T-013-STATIC 一致性与 DIRECT 覆盖断言，并须统一 04/05/06 与缺口报告。两个独立设计选择（**均未获批**）：**方案 A** 删除 04 的 `project_teams.role_id` 及 FK-05，并**撤销 FK-05 的 DESIGN_PASS**、重新核对复合外键清单/ FK 结论 / DIRECT 覆盖矩阵，与 05、06 模型一致；**方案 B** 保留 `role_id`，但仅补 05 字段与外键不足，必须解决角色基数（一个成员是否可多角色）、离项后 `role_id` 历史语义、与 `user_roles.revoked_at` 的一致性规则，并重新评估 FK-05 的 `NOT NULL` 与 DESIGN_PASS——现有证据不足，**标记为需要补充设计论证** | 可选择方案 A、方案 B，或要求补充影响分析与设计论证、退回设计修订；不得由编制人代选，不得在本轮修改任何设计文档，不得把方案 B 描述为已完整可行 | 字段与外键定义冲突使 DDL 与 DIRECT 测试无法定稿，属 Design Gate 前设计阻断项；方案 B 的角色基数与历史语义尚未解决 | `GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §3、§4；`GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` §2；本文件 2A.9；04 §6.5、05 §3.6、05 §3.6.1、06 §2 | **批准方案 A**：① 移除 `project_teams.role_id`；② 撤销 FK-05 原 `DESIGN_PASS`；③ 保留 `user_roles` 作为角色授权关系；④ 有效成员关系校验机制必须独立审议；⑤ T-026 继续保持 `CONDITIONAL`；⑥ 不构成 DDL、ORM 或数据库实施授权 | **批准（方案 A）** | **负责人于 2026-12-13 会话中明确批准方案 A；方案 B 未获批，其七项论证缺口保留** | **2026-12-13** | **PENDING（签署凭证待补）** | 已批准（签署凭证 PENDING，非已签署完成） |
| D-11 | SCOPE-OPEN-01/02/05 负责人签署 | 审议 SCOPE-OPEN-01 `user_roles.supplier_id`、SCOPE-OPEN-02 `companies` RLS、SCOPE-OPEN-05 第一批 9 表冻结；技术决定已作出不等于负责人签署；不得自动关闭任何 SCOPE 项 | 可逐项签署、退回或要求补充材料；不得批量自动关闭 | 三项均为 B1 直接测试前置，签署状态决定范围能否冻结 | `GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md` D-11；本文件 §3.1、§3.2、§3.5、GD-04 | **逐项批准**：SCOPE-OPEN-01 批准（P0 `supplier_id` 可空、不建 FK、P3 补 FK、五列唯一键 `NULLS NOT DISTINCT`）；SCOPE-OPEN-02 批准并增加 fail-closed 验收要求（无有效上下文返回 0 行、跨租户 0 行、`cp_app` 无写权限、须真实 PG 验证、当前不得标记测试通过）；SCOPE-OPEN-05 **有条件批准**（仅冻结表名/数量/迁移顺序，排除 `project_teams.role_id` 与 FK-05，结构变化须重新审查）；PD-15 单独批准 | **批准（SCOPE-OPEN-05 为有条件批准）** | **负责人于 2026-12-13 会话中逐项明确批准上述三项及 PD-15；三项均未 CLOSED** | **2026-12-13** | **PENDING（签署凭证待补）** | 已批准（签署凭证 PENDING，非已签署完成；均非 CLOSED） |
| D-12 | 静态校验边界 | 审议接受 FIX-004 静态校验 58 PASS 的边界：只证明文件、编号、分类、状态和审议材料一致；不代表真实 PostgreSQL 测试通过、不代表 Design Gate PASS、不代表 B1 授权 | 可要求补充校验或退回复审；不得把静态 PASS 解释为实施证据 | 静态一致性与真实数据库行为证据不可互相替代 | `GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` §6、§8；`tools/gd06_b1_scope_review_validator_v1_result.json` | **批准**：将现有结果（`exit_code=0`、`PASS=58`、`FAIL=0`、`failures=[]`）作为静态文档一致性证据；严格限定为仅证明验证器覆盖范围内的静态检查通过，不代表 PostgreSQL 测试通过、不代表数据库结构已实现、不代表 G0/Design Gate 放行、不代表 B1/B2/B3 获授权；相关文档变更后须重新执行静态验证 | **批准（证据边界确认）** | **负责人于 2026-12-13 会话中明确批准该证据边界及重新执行要求** | **2026-12-13** | **PENDING（签署凭证待补）** | 已批准（签署凭证 PENDING，非已签署完成） |
| D-13 | T-013 拆分审议决定 | 单独审议是否接受 T-013-STATIC、T-013-PG，以及是否将 T-013-PG 纳入 B1 候选；PG 子项必须等待 B1 和数据库实施授权；两个子项均不是新增正式测试编号 | 可拒绝拆分、要求另行编号设计或退回复审；不得在未授权时执行 PG 子项 | T-013 原断言混合静态核验与真实空库建表，需分离证据性质并保持正式编号稳定 | `GD06_B1_27_YES_TESTS_REVIEW_001.md` T-013；`GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` §1、§1.1 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 | 待负责人填写与签署（未签署） |

### 2A.12 本轮状态保护

| 项 | 当前状态 | 本轮是否改变 |
|---|---|---|
| GD-06 | DEFER，等待负责人正式审议 | 否 |
| GD-07 | HOLD | 否 |
| Design Gate / G0 | HOLD | 否 |
| B1 | **NOT AUTHORIZED**（2026-12-14 纠偏：此前的"会话授权"无法核实，`B1_IMPLEMENTATION_AUTHORIZATION_001.md` 已改为 `NOT VERIFIED / NOT AUTHORIZED`） | 是（纠偏：AUTHORIZED → NOT AUTHORIZED） |
| B2/B3 | NOT AUTHORIZED | 否 |
| ORM/Alembic | **NOT AUTHORIZED**（2026-12-14 纠偏：此前标为 AUTHORIZED，依据无法核实） | 是（纠偏：AUTHORIZED → NOT AUTHORIZED） |
| DDL/DML | **NOT AUTHORIZED**（2026-12-14 纠偏：此前标为 AUTHORIZED，依据无法核实；实施已在授权未核实时执行，见下注） | 是（纠偏：AUTHORIZED → NOT AUTHORIZED） |
| SCOPE-OPEN-01~05 | 01/02/05 项目负责人已批准（2026-12-13，签署凭证 PENDING）；03/04 项目负责人签署待定；全部非 CLOSED | 是（仅决策记录与文档同步；未 CLOSED） |
| PD-15 | 项目负责人已批准（2026-12-13，签署凭证 PENDING）；非 CLOSED | 是（仅决策记录；未 CLOSED） |
| D-01~D-13 | D-01/D-10/D-11/D-12 已批准（2026-12-13，签署凭证 PENDING）；D-02~D-09、D-13 仍待填写 | 是（仅前四项决策记录） |
| 452 条测试 | 全部 NOT TESTED | 否 |
| 业务数据库表 / 业务 ORM / Alembic 业务迁移 | 0 / 0 / 0 | 否 |

> **2026-12-14 纠偏注（`B1-GOVERNANCE-CORRECTION-001`）：** 上表"0 / 0 / 0"为 2026-12-13 本轮快照，保留为历史事实。此后提交 `ed1937d` 已在授权依据**未核实**的情况下执行 B1 实施（九表、迁移、RLS、角色均已落地于开发库与 CI 临时库）。该实施事实**不改变** B1/B2/B3 与 ORM/Alembic、DDL/DML 的 `NOT AUTHORIZED` 状态；GD-06 `DEFER`、GD-07 `HOLD`、G0/Design Gate `HOLD` 亦不变。本实施属"实施已执行、授权未核实、暂不验收、不可部署"。

### 2A.13 决策依赖关系

> 本节只说明 D-01~D-13 之间的**决定先后关系**。依赖关系不产生任何实施授权，不改变任何签署状态，也不替代任何独立决定；前置项未完成时，后续项不得视为已具备决定条件。

| 决策 | 依赖对象 | 依赖性质 | 前置项未完成时的处理 |
|---|---|---|---|
| D-02（21 条真实 PostgreSQL 必须候选） | D-01 候选范围决定；D-11 相关 SCOPE 决定 | D-02 的候选范围建立在 D-01 的分类结论之上；执行前置授权与 SCOPE 签署相关（D-11） | 保持待审议；不得先行认定 21 条已被接受为范围，也不得据此执行 |
| D-04（条件候选 T-026 / T-251 / T-398） | D-10 对 `project_teams.role_id` 字段与外键方向的决定 | 依赖仅限 **T-026 的整体设计一致性与 DDL 前置条件**：真实 PG 执行 T-026 需要可确定的 `project_teams` 表结构，该表结构定稿依赖 D-10 的字段与外键方向决定。**T-026 的撤权机制不依赖 D-10**（已由 05 §3.6.1 与 06 §2 第 4 条定义为 `trg_pt_leave_revoke` 置 `user_roles.revoked_at`）。**T-251、T-398 的前置条件与 `role_id` 冲突无关，不绑定到 D-10。** | T-026 保持条件候选，不得升为 MUST；T-251/T-398 按各自原有前置条件处理，不受本依赖影响 |
| D-05（跨阶段拆分） | D-11；SCOPE-OPEN-05；PD-15 的适用边界及负责人签署 | T-014 拆分后的 B1 子项依赖第一批 9 表冻结（SCOPE-OPEN-05）；T-399/T-409/T-416~418 的 P3 断言依赖 PD-15 适用边界与签署 | 拆分建议保留，但不得据此把 P3 断言并入 B1，也不得视为 SCOPE-OPEN-05 或 PD-15 已 CLOSED |
| D-07（T-451 测试范围） | AUDIT-01 对应范围的正式签署确认 | T-451 的 B1 范围须在 AUDIT-01 对应范围取得正式签署确认后才具备决定基础；AUDIT-D1 对设计方案 A 的批准**不等于**该范围确认 | T-451 保持待审议候选，不得自动升为 YES |

**说明：**

1. 决策依赖只说明决定的先后关系，**不自动产生任何实施授权**；B1/B2/B3、ORM/Alembic、DDL/DML 仍为 `NOT AUTHORIZED`。
2. 依赖关系不改变 D-01~D-13 的签署状态（D-01/D-10/D-11/D-12 已批准但签署凭证 PENDING；D-02~D-09、D-13 仍 `待填写`），也不改变 GD-06 `DEFER`、GD-07 `HOLD`、G0 `HOLD`。
3. 若前置项被负责人 REJECT 或 DEFER，依赖它的后续项随之保持待审议，不得由编制人或 AI 推定结论。
4. 依赖关系不重新审议 AUDIT-D1 已批准的设计方案 A，也不改变方案 B 未批准的状态。
5. SCOPE-OPEN-01/02/05 与 PD-15 当前为“技术决定已作出、项目负责人已批准（2026-12-13，签署凭证 PENDING）、非 CLOSED”；SCOPE-OPEN-03/04 为“技术决定已作出、项目负责人签署待定、非 CLOSED”。依赖它们的决定不得被解释为已完成签署或已获实施授权。

---

## 3. SCOPE-OPEN-01 至 SCOPE-OPEN-05

> 以下每项均已由技术负责人作出正式技术决定，状态为 `TECHNICAL_DECISION_MADE`；SCOPE-OPEN-01、02、05 已于 2026-12-13 获项目负责人批准（签署凭证 PENDING），SCOPE-OPEN-03、04 仍为项目负责人签署待定，因此**均未 CLOSED**。项目负责人签署完成并补齐签署凭证后，才可按各自关闭条件更新状态。

### 3.1 SCOPE-OPEN-01：`user_roles.supplier_id`

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人已批准（2026-12-13 会话内明确批准）；签署凭证 PENDING；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未就 P0 是否保留 `supplier_id` 可空列、唯一键列数与 P3 兼容路径作出书面决定。（2026-12-13 已批准，见决策栏） |
| 设计影响 | 影响 `user_roles` DDL、唯一键列数、P3 新增 `suppliers` 后的 FK 补充与数据迁移。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准 P0 保留 `supplier_id` 可空列，不建 FK，P3 补 FK。** 唯一键保持 `(tenant_id, user_id, role_id, project_id, supplier_id)`，使用 `NULLS NOT DISTINCT`；P3 完成 `suppliers` 设计后补充 `(tenant_id, supplier_id)` FK。 |
| 可选方案（供追溯） | A（技术决定）：P0 可空列 + 无 FK，唯一键含 `supplier_id`（`NULLS NOT DISTINCT`）；B：P0 不建列，唯一键 4 列，P3 新增列并重建；C：P0 同时建 `suppliers` 与 FK（当前不可行）。 |
| 决策栏 | 项目负责人决定：**批准**（P0 `supplier_id` 允许 NULL；P0 不设该字段外键；P3 满足授权与验收条件后再增外键；五列组合唯一键采用 `NULLS NOT DISTINCT`；不得提前实施 P3 内容）；决定理由：**负责人于 2026-12-13 会话中逐项明确批准上述内容**；决定日期：**2026-12-13**；签署：**PENDING（签署凭证待补，不得视为已完成签署）** |
| 是否阻塞 B1 | **是**。B1 第一批 9 表包含 `user_roles`，唯一键列数未定则迁移规格无法冻结。 |
| 是否阻塞后续阶段 | **是**。P3 供应商域与 `supplier_id` 数据迁移依赖本决策。 |
| 所需证据 | 项目负责人书面签署；迁移规格与 05 数据字典 §3.6.1 一致；P3 兼容性说明。 |

### 3.2 SCOPE-OPEN-02：`companies` RLS

| 字段 | 内容 |
|---|---|
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人已批准并增加 fail-closed 验收要求（2026-12-13 会话内明确批准）；签署凭证 PENDING；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未书面确认 `companies` 自读策略与 `cp_app` 写权限边界。（2026-12-13 已批准，见决策栏） |
| 设计影响 | 影响租户根可见性、第一批 9 表 RLS 首表策略、公司主数据写入边界。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准 companies 自读 RLS，`cp_app` 无写权限。** 仅允许当前有效租户读取对应公司行；无有效上下文返回 0 行；跨租户读取返回 0 行；`cp_app` 不具备 `INSERT`、`UPDATE`、`DELETE` 权限；公司主数据仅由受控迁移角色或受控管理员维护。 |
| 可选方案（供追溯） | A（技术决定）：自读策略 + `cp_app` 无写权；B：普通 `tenant_id` 复合策略（不适用租户根）；C：不启用 RLS（不可接受）。 |
| 决策栏 | 项目负责人决定：**批准**（租户隔离 RLS；`cp_app` 不具备 `INSERT`/`UPDATE`/`DELETE`；无有效租户上下文必须 fail-closed、查询返回 0 行；跨租户查询返回 0 行；后续必须通过真实 PostgreSQL 测试验证 RLS 行为与数据库权限；当前无真实 PG 验证证据，**不得标记为测试通过**）；决定理由：**负责人于 2026-12-13 会话中明确批准并增加 fail-closed 验收要求**；决定日期：**2026-12-13**；签署：**PENDING（签署凭证待补，不得视为已完成签署）** |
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
| 当前状态 | **技术决定已作出（TECHNICAL_DECISION_MADE，2026-12-07）；项目负责人已附条件批准（2026-12-13 会话内明确批准）；签署凭证 PENDING；非 CLOSED** |
| 原 OPEN 原因 | 项目负责人尚未书面冻结第一批 9 张表及迁移顺序。（2026-12-13 已附条件批准，见决策栏） |
| 设计影响 | 影响 B1 迁移范围、复合外键目标唯一键、范围矩阵版本冻结。 |
| 技术负责人决定（TECHNICAL_DECISION_MADE，2026-12-07） | **批准冻结第一批 9 张核心表，名单与 GD-04 完全一致：** `companies`、`users`、`roles`、`permissions`、`role_permissions`、`project_groups`、`projects`、`project_teams`、`user_roles`。**不得出现不同文件中的表名、数量和顺序不一致。** |
| 可选方案（供追溯） | A（技术决定）：冻结 9 张；B：冻结 8 张（缺 `project_groups`，外键不可执行）；C：扩展第一批（混入 B2 表，范围失控）。 |
| 决策栏 | 项目负责人决定：**有条件批准**——① 仅冻结表名、数量与迁移顺序；② 不冻结字段、主键、外键、索引、触发器及约束细节；③ 明确排除 `project_teams.role_id` 与 FK-05；④ 有效成员关系校验机制独立审议；⑤ D-10 决策落实后同步 04/05/06；⑥ 后续结构变化必须重新审查；⑦ 不代表 DDL、ORM 或数据库实施授权。决定理由：**负责人于 2026-12-13 会话中明确批准上述有条件冻结范围**；决定日期：**2026-12-13**；签署：**PENDING（签署凭证待补，不得视为已完成签署）** |
| 是否阻塞 B1 | **是**。范围未冻结则 B1 迁移无法启动。 |
| 是否阻塞后续阶段 | **是**。第二批/第三批的边界与迁移顺序依赖第一批冻结结果。 |
| 所需证据 | 项目负责人签署的 9 表清单；范围矩阵版本冻结记录；迁移顺序确认。 |

**统一说明：** SCOPE-OPEN-01、02、05 当前为 **技术决定已作出（`TECHNICAL_DECISION_MADE`）、项目负责人已批准（2026-12-13，签署凭证 PENDING）、非 CLOSED**；SCOPE-OPEN-03、04 仍为 **技术决定已作出、项目负责人签署待定、非 CLOSED**。本文件未关闭任何一项，也未将其描述为已实施或已验证。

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
| 技术决定状态 | **TECHNICAL_DECISION_MADE（2026-12-07）；项目负责人已批准（2026-12-13 会话内明确批准）；签署凭证 PENDING；非 CLOSED** |
| 项目负责人决定 | **批准**（库存表采用项目级 RLS；后续实施必须验证 RLS、触发器、真实 PostgreSQL 测试、`proconfig` 与 `EXECUTE` 权限；当前无真实数据库验证证据，不得标记为验证通过；不授权库存、物料或调拨业务功能实施） |
| 决定理由 | **负责人于 2026-12-13 会话中明确批准上述内容** |
| 决定日期 | **2026-12-13** |
| 签署状态 | **PENDING（签署凭证待补，未生效；不得视为已完成签署）** |
| 是否阻塞 B1 第一批 9 表 | **否**。PD-15 不阻塞第一批 9 张核心表的设计冻结与 B1 迁移范围。 |
| 是否阻塞后续阶段 | **是**。阻塞任何库存表、库存调拨、库存不变量函数的实施；对应 P3 库存/调拨。 |
| 所需证据 | 项目负责人签署的决策记录；库存 RLS/触发器 SQL；跨项目调拨与同租户隔离的真实 PG 测试；函数 `proconfig` 与 EXECUTE 权限核验。 |

**状态说明：** PD-15 当前为“技术决定已作出、项目负责人已批准（2026-12-13，签署凭证 PENDING）”，**非 CLOSED**。PD-15 与 SCOPE-OPEN 项相互独立，不因 GD-04 或 SCOPE-OPEN-05 的技术决定而自动关闭或自动授权实施；本次批准同样**不授权**库存、物料或调拨业务功能实施。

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
| PD-15 | 本文件记录技术决定（项目级 RLS）；**2026-12-13 项目负责人已批准，签署凭证 PENDING**；**非 CLOSED** | 本文件第 4 节；`docs/engineering/P0_B_OPEN_DECISIONS.md` 原始 OPEN 记录保留 |
| OI-01~OI-15 | 全部保持 **OPEN**；本轮未关闭任何一项 | `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md` §6；`docs/engineering/16_OPEN_ISSUES.md` |
| T-451 / T-452 | 均 **NOT TESTED**；T-451 为方案 A 必测（A~E 子场景）；T-452 为方案 B 条件测试，方案 B 未批准 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`；`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` |

**禁止事项：** 不得因本文件记录技术决定而改变上述任何批准状态；不得将“技术决定已作出”表述为“已批准实施”；不得将“设计已决定”表述为“实施已完成或已验证”。

---

## 6. 项目负责人签署区

> 以下签署栏：D-01、D-10、D-11、D-12 已按 2026-12-13 会话批准结果如实回填决定内容，**签署列仍为 `PENDING`**；其余各栏留空。**不得代替项目负责人填写；不得使用虚构姓名、虚构签名或虚构日期。**

### 6.1 逐项签署汇总表（用于跟踪，不替代各节独立决定栏）

| 编号 | 事项 | 技术负责人决定（2026-12-07） | 项目负责人决定 | 决定类型（APPROVE / REJECT / DEFER / REQUEST REVISION） | 决定理由 | 决定日期 | 项目负责人签署 |
|---|---|---|---|---|---|---|---|
| GD-01 | G0/G1/G2 阶段分离 | 批准 A：G0/G1/G2 分离；G0 PASS 不自动授权 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-02 | `user_roles.supplier_id` | 批准 A：P0 可空列、不建 FK、P3 补 FK | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-03 | `companies` RLS | 批准 A：自读策略、`cp_app` 无写权 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-04 | 第一批 9 张表 | 冻结 9 张及迁移顺序；增删须重新决策 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-05 | 阶段条件拆分 | 批准 G0/G1/B1/G2 条件拆分；真实 PG 验证不得删除 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-06 | B1 测试子集 | **DEFER**：不冻结；452 条测试映射已于 2026-12-12 完成（映射完成 ≠ 测试执行完成；452 条仍全部 NOT TESTED），负责人仍待逐项审议 D-01~D-13 | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| GD-07 | Design Gate | **维持 HOLD**；独立 Gate 复核前不得 PASS | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-01 | `user_roles.supplier_id` | P0 可空列、不建 FK、P3 补 FK；非 CLOSED | 批准（P0 允许 NULL、不设 FK、P3 满足条件后再增 FK、五列唯一键 `NULLS NOT DISTINCT`） | APPROVE（有条件：不得提前实施 P3） | 负责人 2026-12-13 会话中明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| SCOPE-OPEN-02 | `companies` RLS | 自读 RLS；`cp_app` 无写权；非 CLOSED | 批准，并增加 fail-closed 验收要求（无有效上下文返回 0 行、跨租户 0 行、`cp_app` 无 INSERT/UPDATE/DELETE、须真实 PG 验证、当前不得标记测试通过） | APPROVE（含 fail-closed 验收条件） | 负责人 2026-12-13 会话中明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| SCOPE-OPEN-03 | `audit_logs.actor_id` | 可空复合 FK；`ON DELETE SET NULL (actor_id)`；`tenant_id` NOT NULL；系统操作 NULL；不级联删除审计；需真实 PG16 验证；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-04 | `idempotency_records` TTL | P0 不自动清理；P1 前定 TTL/归档/清理/保留；非 CLOSED | 待填写 | 待选择 | 待填写 | 待填写 | 待签署 |
| SCOPE-OPEN-05 | 第一批 9 表冻结 | 冻结 9 张，与 GD-04 完全一致；非 CLOSED | 有条件批准：仅冻结表名/数量/迁移顺序；不冻结字段、主键、外键、索引、触发器及约束细节；排除 `project_teams.role_id` 与 FK-05；有效成员关系校验机制独立审议；D-10 落实后同步 04/05/06；后续结构变化重新审查；不代表 DDL/ORM/实施授权 | APPROVE（有条件） | 负责人 2026-12-13 会话中明确批准该有条件冻结范围 | 2026-12-13 | **PENDING**（签署凭证待补） |
| PD-15 | 库存表项目级 RLS | 启用项目级 RLS；不纳入 B1 9 表；不授权库存/调拨实施；非 CLOSED | 批准（项目级 RLS；后续须验证 RLS、触发器、真实 PG 测试、`proconfig` 与 `EXECUTE` 权限；当前不得标记验证通过；不授权库存/物料/调拨功能实施） | APPROVE | 负责人 2026-12-13 会话中明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| D-01 | 候选范围分类 | 技术建议（非负责人决定）：27 YES 分类 21/3/3，不等于 B1 授权 | 批准接受 21/3/3 分类，仅作候选范围决策基线 | APPROVE | 负责人 2026-12-13 会话中明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| D-02 | B1 真实 PG 必须候选 | 技术建议（非负责人决定）：21 条候选；接受范围后仍需 G1 授权；依赖 D-01 与 D-11（见 2A.13） | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-03 | T-013-STATIC 静态候选 | 技术建议（非负责人决定）：内部静态子项；不新增编号、不计入 452、不冒充 PG | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-04 | 条件候选 | 技术建议（非负责人决定）：T-026/T-251/T-398 保留前置条件，不自动升 MUST；T-026 撤权机制由 05 §3.6.1 / 06 §2 第 4 条定义（`role_id` 不是撤权机制），仅其整体设计与 DDL 前置依赖 D-10；T-251/T-398 前置条件与 `role_id` 冲突无关（见 2A.13） | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-05 | 跨阶段拆分 | 技术建议（非负责人决定）：T-013/T-014/T-399/T-409/T-416/T-417/T-418 拆分，正式编号不变；依赖 D-11、SCOPE-OPEN-05 与 PD-15 适用边界（见 2A.13） | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-06 | 排除项 | 技术建议（非负责人决定）：T-006/T-414/T-415/T-452 不进入当前 B1 必须范围 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-07 | T-451 方案 A | 技术建议（非负责人决定）：方案 A 设计已批准，但 T-451 是否纳入 B1 范围待审议；A~E 子场景逐项审议，不自动升 YES；依赖 AUDIT-01 对应范围签署确认（见 2A.13） | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-08 | T-452 方案 B | 技术建议（非负责人决定）：方案 B 未批准，不进入 B1，未来须独立决策 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-09 | 首批 9 表 DIRECT 补测 | 技术建议（非负责人决定）：六张 DIRECT=0、三张部分 DIRECT 另编号设计，不改 452 原计划 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |
| D-10 | `project_teams.role_id` 字段/外键冲突 | 技术建议（2026-12-07，历史记录）：当时两个设计选择均未获批——方案 A 删除 04 的 `role_id` 与 FK-05，并撤销 FK-05 的 DESIGN_PASS、重新核对复合外键清单/FK 结论/DIRECT 覆盖矩阵；方案 B 保留 `role_id`，但需先解决角色基数、离项后 `role_id` 历史语义与 `revoked_at` 一致性、FK-05 `NOT NULL` 与 DESIGN_PASS 重新评估，现有证据不足，标记为需要补充设计论证；Design Gate 前解决，继续作为设计阻断 | 批准方案 A：移除 `project_teams.role_id`；撤销 FK-05 原 DESIGN_PASS；保留 `user_roles` 作为角色授权关系；有效成员关系校验机制独立审议；T-026 保持 CONDITIONAL；不构成 DDL/ORM/数据库实施授权 | APPROVE（方案 A） | 负责人 2026-12-13 会话中明确批准方案 A；方案 B 未获批，七项论证缺口保留 | 2026-12-13 | **PENDING**（签署凭证待补） |
| D-11 | SCOPE-OPEN-01/02/05 签署 | 技术建议（非负责人决定）：技术决定不等于签署，不自动关闭 SCOPE 项 | 逐项批准 SCOPE-OPEN-01、02（含 fail-closed）、05（有条件）；PD-15 单独批准；均非 CLOSED | APPROVE（05 为有条件） | 负责人 2026-12-13 会话中逐项明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| D-12 | 静态校验边界 | 技术建议（非负责人决定）：FIX-004 58 PASS 仅为一致性证据，非 PG PASS/Gate PASS/B1 授权 | 批准作为静态文档一致性证据（`exit_code=0`、`PASS=58`、`FAIL=0`、`failures=[]`），并接受六项严格限定；文档变更后重新执行 | APPROVE | 负责人 2026-12-13 会话中明确批准 | 2026-12-13 | **PENDING**（签署凭证待补） |
| D-13 | T-013 拆分决定 | 技术建议（非负责人决定）：STATIC/PG 为内部子项；PG 等待 B1 与数据库实施授权 | 待填写 | 待填写 | 待填写 | 待填写 | 待填写 |

### 6.2 签署规则

1. 每项必须独立填写“决定类型 + 决定理由 + 决定日期 + 签署”，不得只勾选方案。
2. `DEFER` 或 `REQUEST REVISION` 视为未批准，对应事项继续保持 OPEN/HOLD。
3. 任何批准只对该编号事项生效，不得外推为其他 GD/SCOPE/PD 项的批准。
4. 本签署区不得由编制人、技术审查人或 AI 代签。
5. 技术负责人已作出的决定不因项目负责人尚未签署而失效或回退；项目负责人已于 2026-12-13 对 D-01、D-10、D-11（含 SCOPE-OPEN-01/02/05）与 PD-15 明确批准，可据实记录；但签署凭证 `PENDING` 期间不得标记为已完成签署，也不得据此开展任何实施。
6. D-01~D-13 的“技术建议”与“备选决定”不构成项目负责人选择；决定、决定类型、决定理由、决定日期与签署必须由项目负责人逐项填写。**例外说明（2026-12-13）**：D-01、D-10、D-11、D-12 已由项目负责人在会话中逐项明确批准，本表据此填写批准内容与理由，日期记为 2026-12-13；**签署凭证状态为 `PENDING`**，未伪造签名、凭证编号或审批流水号。
7. **签署凭证待补不得倒推为“未作出决定”**：已明确作出的决定内容保留在记录中；同时，签署凭证 PENDING 期间，任何决定均不得表述为“已完成签署”或“已生效实施授权”。

---

## 7. 状态管理规则

> 本节明确 2026-12-07 技术决定记录后的状态口径。

1. **四类状态必须区分：** 技术负责人技术决定（`TECHNICAL_DECISION_MADE`）、项目负责人签署状态、设计 Gate 状态、实施授权状态，四者不得互相替代。
2. **技术决定记录：** GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 已记录为 `TECHNICAL_DECISION_MADE`；这不等于项目负责人批准。
3. **项目负责人签署：** D-01、D-10、D-11（含 SCOPE-OPEN-01/02/05）与 PD-15 已于 2026-12-13 获项目负责人明确批准，**签署凭证状态为 `PENDING`**；D-02~D-09、D-13 及 GD-01~GD-07、SCOPE-OPEN-03/04 的签署栏仍为“待填写/待签署”。批准内容不得被描述为已签署完成、已生效或已获实施授权。
4. **SCOPE 状态：** SCOPE-OPEN-01/02/05 已获项目负责人批准（签署凭证 `PENDING`）；SCOPE-OPEN-03/04 仍为“技术决定已作出、签署待定”；**均未 CLOSED**。CLOSED 必须等待签署凭证补齐并满足各自关闭条件。
5. **PD-15：** 技术决定已作出，项目负责人已批准（2026-12-13，签署凭证 `PENDING`），**非 CLOSED**；不因 GD-04/SCOPE-OPEN-05 的技术决定或批准而自动关闭或自动授权实施。
6. **GD-06：** 保持 **DEFER**；452 条测试映射已完成，候选范围审议材料与 FIX-004 独立技术复核已完成；测试子集仍未冻结；项目负责人已就第一批 D-01、D-10、D-11、D-12 作出决定（2026-12-13，签署凭证 `PENDING`），其余 D-02~D-09、D-13 尚未逐项决定；452 条测试仍为 0 执行、452 NOT TESTED；不得擅自标记测试通过或将技术审议表述为负责人批准。
7. **GD-07：** 保持 **HOLD**；不得仅以 B1/G2 真实 PG 测试尚未执行作为 G0 不通过的理由；G0 自身未解决的设计阻断、证据缺口及负责人决策记录仍须复核；独立 Gate 复核前不得改为 PASS。
8. **Design Gate：** 仍为 **HOLD**；技术决定记录、文件提交或推送均不解除 HOLD。
9. **实施授权：** B1/B2/B3 仍为 **NOT AUTHORIZED**；任何技术决定、签署或 Gate 复核都不得被解释为实施授权；实施授权必须独立签发。
10. **已决定 ≠ 已实施/已验证：** 任何技术方案获批或决定，不代表其代码、ORM、Alembic 迁移、数据库表、角色、RLS 或函数已经创建或验证。
11. **未决定项保持原状：** 未被本轮明确决定的 PD（PD-01~05、PD-06~14、PD-16~19）与 OI-01~OI-15 全部保持原状态，不得自动关闭。
12. **冲突处理：** 若发现源文件之间或决策之间存在冲突，记录为 OPEN，不自行推断、不擅自补齐。
13. **逐项生效：** 项目负责人签署必须逐项进行；GD-01~GD-07 不得整体自动批准，SCOPE 项不得因关联 GD 项而自动关闭，PD-15 必须独立处理。
14. **D-01~D-13：** D-01、D-10、D-11、D-12 已按 2026-12-13 会话批准结果回填（签署凭证 `PENDING`）；D-02~D-09、D-13 仍保持待负责人填写与签署；技术建议不等于决定类型选择，不得自动 APPROVE、REJECT、DEFER 或 REQUEST REVISION。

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
| 10 | GD-06 保持 DEFER | 通过（未冻结子集；452 条测试映射已于 2026-12-12 完成，但 452 条仍全部 NOT TESTED，映射完成不得表述为测试执行完成） |
| 11 | GD-07 保持 HOLD | 通过（未改为 PASS） |
| 12 | 所有未决定 PD/OI 保持原状态 | 通过（PD-15 外全部 PD 与原状态一致；OI-01~15 全部 OPEN） |
| 13 | 项目负责人签署状态真实保留 | 通过（全部待填写/待签署，无虚构签名或日期） |
| 14 | 无任何代码或数据库修改 | 通过（本轮仅文档修改；`git status` 变更见交付报告） |
| 15 | 文档引用、表格、Markdown 格式检查 | 通过（实际执行结果见交付报告；未执行项标注 NOT RUN） |
| 16 | v2.2 版本与本轮基线记录 | 通过（历史基线 `08e9266` 保留；决策包更新基线 `1892966` 与材料补正基线 `5522a4c` 独立记录，互不覆盖） |
| 17 | D-01~D-13 完整纳入且负责人栏空白 | 通过（13/13 项均有决定、类型、理由、日期、签署栏，全部 `待填写`） |
| 18 | 452 映射统计与拆分口径 | 通过（452、YES=27、REVIEW=8、NO=417；27 YES 为 21/3/3；36 主矩阵 SPLIT=7，未混用） |
| 19 | T-013、T-451/T-452、role_id、9 表覆盖缺口 | 通过（按现有审议文件记录，未改历史状态或编号） |
| 20 | FIX-004 证据边界与状态保护 | 通过（58 PASS 仅静态一致性；GD-06 DEFER、GD-07 HOLD、G0 HOLD、B1/B2/B3 NOT AUTHORIZED 未改变） |
| 21 | F-01 补正完整性 | 通过（2A.9 已纳入 04 §6.5 与 FK-05 DESIGN_PASS、05 §3.6 缺 `role_id`、05 §3.6.1 `trg_pt_leave_revoke` 撤权机制、06 §2 职责划分与第 4 条撤权规则、T-26 原始断言、9 表 DDL 与 DIRECT 设计影响、三文档统一要求；方案 A / 方案 B 并列，均标注未获批且未代选） |
| 26 | F-01 语义修正（本轮） | 通过（2A.9 明确区分“`role_id` 字段/外键一致性”与“`left_at`→`trg_pt_leave_revoke`→`revoked_at` 离项撤权机制”；不再把 `role_id` 与 `revoked_at` 描述为二选一；方案 A 写明需撤销 FK-05 的 DESIGN_PASS 并重新核对清单/结论/DIRECT 矩阵；方案 B 的 7 项角色基数与历史语义问题全部标记为待补充设计证据，未宣称可行） |
| 27 | F-01 跨节一致性（2A.9 / D-04 / D-10 / 2A.13 / 6.1 / 第 8 节） | 通过（D-04 仅将 T-026 的整体设计与 DDL 前置绑定 D-10，撤权机制不绑定；T-251/T-398 前置条件明确与 `role_id` 冲突无关；各节表述一致） |
| 22 | F-02 语义歧义消除 | 通过（2A.8、2A.6、D-07 与 6.1 汇总均明确：方案 A 设计已批准、方案 B 未批准、T-451 范围为独立决定、不自动升 YES、D-07 不重新审议 AUDIT-D1） |
| 23 | F-03 决策依赖关系 | 通过（新增 2A.13：D-02→D-01/D-11；D-04→D-10；D-05→D-11/SCOPE-OPEN-05/PD-15；D-07→AUDIT-01 范围签署；明确依赖不产生实施授权） |
| 24 | F-04 旧口径统一 | 通过（6.1 GD-06 行、8.10、GD-06 方案 A 行均标注映射已于 2026-12-12 完成且 452 条仍全部 NOT TESTED；未把映射完成表述为测试执行完成） |
| 25 | F-05 DIRECT 统计表修复 | 通过（2A.7 改为逐表 9 行：6 张 `DIRECT=0`、3 张部分 DIRECT；不再出现“部分 DIRECT（3 张）”；DIRECT/SHARED/REFERENCE/STATIC 保持独立） |

> **本表时点说明**：第 1～27 行记录的是 2026-12-07 技术决定记录轮次的自检结果（当时负责人签署栏全部空白），作为历史记录保留。**2026-12-13 状态更新**：D-01、D-10（方案 A）、D-11（SCOPE-OPEN-01/02/05，其中 05 为有条件批准）、PD-15、D-12 已获项目负责人明确批准，签署凭证 `PENDING`；D-02~D-09、D-13、GD-01~GD-07、SCOPE-OPEN-03/04 仍为待填写/待签署。GD-06 `DEFER`、GD-07 `HOLD`、G0 `HOLD` 未改变。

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
- 本轮仅更新唯一主决策文件；候选审议原文件、FIX-004 校验器与结果 JSON、004 映射与原始 452 条测试计划均作为证据保留，未被覆盖。
- D-01~D-13 中，D-01、D-10、D-11、D-12 已由项目负责人于 2026-12-13 在会话中明确批准并据实记录（签署凭证 `PENDING`）；D-02~D-09、D-13 仍为待负责人审议事项，未选择任何决定类型，未填写负责人理由、日期或签署。
- **2026-12-13 决策记录同步轮次**：本轮仅做决策记录与设计文档同步（04 §6.5/FK-05、05 §3.6/§3.6.1/§10、06 §2），未创建任何 DDL、ORM/Alembic 迁移，未连接数据库，未执行测试；未改变 GD-06 `DEFER`、GD-07 `HOLD`、G0 `HOLD`、B1/B2/B3 与 ORM/Alembic、DDL/DML 的 `NOT AUTHORIZED` 状态；未伪造签名、签署凭证编号或审批流水号。
- 本轮材料补正（F-01~F-05）只修改本文件：`04_DATABASE_DESIGN.md`、`05_DATA_DICTIONARY.md`、`06_RBAC_PERMISSION_MATRIX.md`、原始 452 条测试计划、004 JSON、候选测试矩阵与全部历史审计证据均保持原样，未修改。
- 本轮 F-01 语义修正（`CONSTRUCTION-GD06-F01-SEMANTIC-CORRECTION-002`）同样只修改本文件的 2A.9、D-04、D-10、2A.13、6.1 与第 8 节自检；仅澄清“字段/外键冲突”与“离项撤权机制”为两个不同问题，未选择方案 A 或 B，未改设计文档，未改变任何授权或签署状态。
- T-013-STATIC 与 T-013-PG 仅为内部子项标识；T-013-PG 未获授权执行，本轮未创建数据库、未执行 DDL、未连接真实数据库。
- **2026-12-14 治理纠偏轮次（`B1-GOVERNANCE-CORRECTION-001`）**：本轮仅修改治理文件（本文件、`docs/decision/20261213/B1_IMPLEMENTATION_AUTHORIZATION_001.md`、`docs/reports/P0_B1_DATABASE_IMPLEMENTATION_001_REPORT.md`）并新增纠偏报告；**未修改任何业务代码、ORM、迁移、数据库角色或 RLS，未执行任何 DDL/DML，未连接数据库执行写操作，未执行 downgrade**。本轮将此前误标的 B1 与 ORM/Alembic、DDL/DML `AUTHORIZED` 纠正为 `NOT AUTHORIZED`，统一 GD-06 `DEFER`、GD-07 `HOLD`、G0/Design Gate `HOLD`；如实记录 `ed1937d` 的实施已在授权未核实情况下执行，保留其技术证据但标为"暂不验收、不可部署"；未伪造任何签名、审批编号或日期。

---

## 10. 待独立复核事项（本轮不自行结论）

1. **G0 / Gate 独立复核尚未执行。** 本文件提交后，由独立技术负责人（ChatGPT）读取远程仓库并给出 Gate 复核结论；本轮不代替该复核。GD-06 候选范围的 FIX-004 独立技术复核已完成，但其 58 PASS 仅为静态一致性证据，不等同于 Gate 复核、负责人批准或 B1 授权。
2. **项目负责人签署凭证未补齐。** D-01、D-10、D-11（含 SCOPE-OPEN-01/02/05、PD-15）、D-12 已于 2026-12-13 获项目负责人明确批准，但**签署凭证全部为 `PENDING`**；D-02~D-09、D-13 与 GD-01~GD-07、SCOPE-OPEN-03/04 仍待项目负责人逐项填写与签署。当前**没有任何项目负责人正式签章完成的记录**。
3. **Design Gate 仍为 HOLD。** G0 自身未解决的设计阻断、证据缺口及负责人决策记录仍须复核；B1/G2 的真实 PG 测试尚未执行不能单独作为 G0 不通过的理由。
4. **GD-06 保持 DEFER。** 452 条测试映射已完成；GD-06 B1 候选范围审议材料已完成；FIX-004 独立技术复核已完成；B1 测试子集尚未正式冻结；项目负责人仅对 D-01、D-10、D-11、D-12 作出决定（D-11 为逐项批准），**尚未对 D-02~D-09、D-13 作出决定**；不得将技术审议通过或上述批准表述为 B1 授权或 GD-06 已完成。
5. **真实 PostgreSQL 验证仍为 0**（业务表 0、ORM 0、迁移 0、452 条测试 0 执行、GitHub Actions 0 次运行）。该状态属于 **B1/G2 实施与验收证据**；本文件完整保留真实 PG 验证要求，未删除、未降级。
   - **2026-12-14 纠偏注：** 上句为 2026-12-13 前快照。此后提交 `ed1937d` 已在授权未核实时执行 B1 实施，开发库与 CI 临时库均有九表与迁移 `b1_0001_core`，CI Run `49130013231` 成功；但**正式实施授权未核实**，故本项**不能**据此视为 B1/G2 已验收，B1 仍为 `NOT AUTHORIZED`。452 条正式测试仍为 `NOT TESTED`（14 项 B1 验证测试为独立编号，未并入 452 条）。
6. **PD-15 已作出技术决定并经项目负责人批准（2026-12-13，签署凭证 `PENDING`），未关闭；** PD-15 为独立议题，不属于 SCOPE-OPEN-01/02/05；PD-01~05、PD-06~14、PD-16~19 等业务决策仍为 OPEN，本文件未替项目负责人作出决定。
7. **C-08 真实 PostgreSQL 测试环境未在本轮单独决定**，保持 OPEN；其方案仍待后续 G1 前置确认。

---

**文件结束。文件状态：`TECHNICAL_DECISION_MADE — PARTIAL OWNER DECISION RECORDED（D-01/D-10/D-11/D-12，2026-12-13）— OWNER SIGNATURE PENDING — B1/B2/B3 & ORM/Alembic/DDL/DML NOT AUTHORIZED（2026-12-14 纠偏）；GD-06 DEFER / GD-07 HOLD / G0 HOLD`。**
