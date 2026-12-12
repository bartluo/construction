# GD-06 B1 候选范围负责人决策包签署前独立审计 001

> 任务编号：`CONSTRUCTION-GD06-OWNER-DECISION-PRE-SIGNATURE-AUDIT-001`
> 审计性质：**只读审计**。未修改业务源码、数据库设计、原始测试计划、004 JSON、候选审议证据、校验器或结果 JSON；未创建数据库、未执行 DDL/DML、未创建 ORM 或 Alembic 迁移；未替项目负责人作出或签署任何决定。
> 审计结论：**CONDITIONAL PASS**（可进入负责人审议，但存在 3 项须在签署前澄清的条件，见第 11、12 节）。
> 本审计通过不代表项目负责人已签署，不代表 Design Gate PASS，不代表 B1 授权。

---

## 1. 最新远程 HEAD 与基线确认

| 项 | 结果 |
|---|---|
| 执行命令 | `git fetch origin main`；`git rev-parse HEAD`；`git rev-parse origin/main` |
| 本地 HEAD | `bd750e69c451a97daa0713b09f77ad58323cd3bf` |
| `origin/main` | `bd750e69c451a97daa0713b09f77ad58323cd3bf` |
| 本地 HEAD 父提交 | `1892966978f37e4037779b545985e8ec2c43971c` |
| 是否与任务给定 HEAD 一致 | 一致（无新远程提交） |
| 工作区状态 | clean（`git status --short --branch` 无未提交变更） |
| 本轮审计基线 | `bd750e69c451a97daa0713b09f77ad58323cd3bf` |

审计以远程 `main` 实际文件内容为唯一事实来源，未采用任何历史报告或此前 AI 结论作为证据。

## 2. 审计基线含义区分

| 基线 | SHA | 含义 |
|---|---|---|
| 主决策文件历史基线 | `08e9266a70f35b44a8b86f6c2741c292db7a956d` | GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 技术决定作出时的历史基线 |
| 负责人决策包更新起始基线 | `1892966978f37e4037779b545985e8ec2c43971c` | 20261212 决策包更新（v2.1）起始基线 |
| 候选审议历史基线 | `8c0cedfa32e5646784c03399a41467a3659113d1` | 候选范围审议初次基线（结果 JSON `scope_review_baseline`） |
| FIX-002 执行前基线 | `52f604639163606cfd279099bd40511ee4a49f26` | 结果 JSON `fix_task_base` |
| 更早审议基线 | `eee59a313d9349b961f30689f963fd741aa58535` | 结果 JSON `previous_baseline` |
| 本轮审计基线 | `bd750e69c451a97daa0713b09f77ad58323cd3bf` | 本报告 |

上述基线含义不同，未相互覆盖。

## 3. 实际读取的文件

| # | 文件 | 读取范围 |
|---|---|---|
| 1 | `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` | 章节结构、文件控制、2A 全章、第 6.1/7/8/9/10 节 |
| 2 | `docs/audit/20261212/GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` | 全篇 |
| 3 | `docs/audit/20261212/GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md` | 全篇 |
| 4 | `docs/audit/20261212/GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` | §0、§1 全部 36 行、§1.1 |
| 5 | `docs/audit/20261212/GD06_B1_27_YES_TESTS_REVIEW_001.md` | §0~§2 及条件/拆分项 |
| 6 | `docs/audit/20261212/GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` | 8 条处置结论、T-451/T-452 边界 |
| 7 | `docs/audit/20261212/GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` | 全篇 |
| 8 | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py` | 常量、H16 逻辑、结果写盘与后置核验 |
| 9 | `docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1_result.json` | 全篇 |
| 10 | `docs/engineering/04_DATABASE_DESIGN.md` | §6.5 复合外键清单 L2698~L2700、FK 结论表 L2761~L2771 |
| 11 | `docs/engineering/05_DATA_DICTIONARY.md` | §3.6 L112~L118、§3.6.1 |
| 12 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | §1.1 表头与 T-01~T-14、L683、L691、末尾统计行 |
| 13 | `docs/audit/20261207/tools/gd06_tests_mapped_004.json` | 全量 452 条结构化重算 |
| 14 | `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md` | 状态行 L3、结论 L24、方案 A/B 差异 §2 |
| 15 | `docs/engineering/06_RBAC_PERMISSION_MATRIX.md` | L28~L39、L107 |

**未重新执行校验器：** `gd06_b1_scope_review_validator_v1.py` 会写盘覆盖 `_result.json`，属证据文件；本轮为只读审计，仅核对已有结果 JSON 内容，未重跑。结果 JSON 显示 `executed_at=2026-12-12T17:56:03+08:00`、`exit_code=0`、`PASS=58`、`FAIL=0`、`checks` 含 A1~G5 与 H1~H16，`failures=[]`，与主决策文件 2A.10 记录一致。

## 4. D-01 至 D-13 逐项审计结果

审计口径：主题明确性、技术建议证据充分性、备选项完整性、决策间逻辑冲突、是否意外产生实施授权、前置条件明确性、负责人字段完整性。

| 决策 | 主题明确 | 证据充分 | 备选项 | 逻辑冲突 | 意外授权风险 | 前置条件 | 负责人字段 | 审计结论 |
|---|---|---|---|---|---|---|---|---|
| D-01 | 是 | 是（27YES 审议 §2、矩阵 §1） | 是（可调整/退回） | 无 | 无（明示不等于 B1 授权） | 与 D-02 顺序隐含 | 12 栏齐全，全 `待填写` | 通过 |
| D-02 | 是 | 是（矩阵 21 条逐条） | 是（可缩减/暂缓） | 与 D-04 不冲突（T-026 未混入） | 无（须 G1 授权） | 未写明依赖 D-01/D-11 | 齐全，`待填写` | 通过（附条件 F-03） |
| D-03 | 是 | 是（矩阵 §1.1） | 是（可拒绝） | 与 D-05/D-13 三处覆盖 T-013 | 无 | 静态门禁授权未列 | 齐全，`待填写` | 通过（附条件 F-03） |
| D-04 | 是 | 是（2A.3.1 逐项前置） | 是 | 无 | 无（明示不得升级 MUST） | 明确（T-026→role_id；T-251/T-398→静态门禁边界） | 齐全，`待填写` | 通过 |
| D-05 | 是 | 是（矩阵 7 条 SPLIT） | 是 | 与 D-03/D-13 重叠 | 无（明示不得改编号） | **未列 T-014→SCOPE-OPEN-05、T-399/T-409/T-416~418→PD-15** | 齐全，`待填写` | 通过（附条件 F-03） |
| D-06 | 是 | 是（8 条处置 T-006/T-414/T-415、T-452） | 是 | 无 | 无 | 依赖 P1/P3 已说明 | 齐全，`待填写` | 通过 |
| D-07 | 是 | 是（处置文件 T-451 含 A~E） | 是 | **"方案 A 待审议"与 AUDIT-D1 APPROVED 并存易误读** | 无（明示不得升 YES） | 依赖 AUDIT-01 范围签署（矩阵列已记，决策表未记） | 齐全，`待填写` | 通过（附条件 F-02） |
| D-08 | 是 | 是 | 是（仅可另行独立决策） | 无 | 无 | 明确 | 齐全，`待填写` | 通过 |
| D-09 | 是 | 是（缺口报告 §1、§2） | 是 | 与 D-04（T-026）范围交叉但已区分为新编号 | 无（明示另行编号） | 新增测试编号规则未指定格式 | 齐全，`待填写` | 通过 |
| D-10 | 是 | **部分（仅引用 04/05，未纳入 06）** | 是（可要求影响分析/退回设计修订） | 无 | 无（明示本轮不改设计） | 明确 | 齐全，`待填写` | 通过（附条件 F-01） |
| D-11 | 是 | 是（SCOPE-OPEN-01/02/05 分列） | 是（逐项签署/退回） | 无 | 无（明示不得批量关闭） | 明确 | 齐全，`待填写` | 通过 |
| D-12 | 是 | 是（FIX-004 结果 JSON 逐字段核对） | 是 | 无 | 无（三重边界） | 明确 | 齐全，`待填写` | 通过 |
| D-13 | 是 | 是（T-013 专项） | 是 | 与 D-03/D-05 重叠 | 无（明示 PG 子项待授权） | 明确 | 齐全，`待填写` | 通过 |

**结论：** D-01~D-13 共 13 项全部纳入唯一主决策文件（第 2A.11 节 L490~L504，12 列结构完整；第 6.1 节 L678~L690 汇总），负责人决定、决定类型、决定理由、决定日期、项目负责人签署五栏全部为 `待填写`，未发现任何代选、代签、代填日期。

## 5. 21 条真实 PostgreSQL 候选复核

复核方式：以 `gd06_tests_mapped_004.json` 结构化重算 + 测试计划原始断言 + 矩阵逐条对照。

| 编号 | 004 标记 | 阶段 | 真实 PG | 数据库对象 | 共享机制依赖 | 原始断言位置 |
|---|---|---|---|---|---|---|
| T-001 | YES | B1 | 是 | 9 表 SHARED RLS | B1-01/B1-02 | 计划 L12（T-01） |
| T-003 | YES | B1 | 是 | B1-02 上下文 | B1-02 | 计划 L14（T-03） |
| T-004 | YES | B1 | 是 | B1-02 连接池 | B1-02 | 计划 L15（T-04） |
| T-005 | YES | B1 | 是 | 首批 9 表复合 FK（SHARED） | B1-01 | 计划 §1.2（T-05） |
| T-009 | YES | B1 | 是 | 9 表 SHARED RLS | B1-01/B1-02 | 计划 §1.1（T-09） |
| T-010 | YES | B1 | 是 | 9 表 SHARED RLS | B1-01/B1-02 | 计划 §1.1（T-10） |
| T-011 | YES | B1 | 是 | 9 表 SHARED WITH CHECK | B1-01/B1-02 | 计划 §1.1（T-11） |
| T-012 | YES | B1 | 是 | 数据库角色属性 cp_app | B1-02 角色与表 | 计划 §1.1（T-12） |
| T-025 | YES | B1 | 是 | project_teams DIRECT | B1-01 | 计划 §1.4（T-25） |
| T-027 | YES | B1 | 是 | user_roles DIRECT | B1-01 | 计划 §1.4（T-27） |
| T-404~T-408 | YES | B1 | 是 | B1-02 上下文对象 | B1-02 | 计划 Round 16（L683 等） |
| T-410~T-413 | YES | B1 | 是 | B1-02 registry/连接池 | B1-02 | 计划 Round 16（L691 等） |
| T-449/T-450 | YES | B1 | 是 | B1-02 TTL 时钟语义 | B1-02 | 计划 Round 16 |

复核结果：

- 21 条编号与主决策文件 D-02、矩阵 §1、004 JSON 三处完全一致，无缺项、无多项。
- 21 条全部为 `need_pg=YES`、`b1_candidate=YES`、`stage=B1`，与"真实 PostgreSQL 必须候选"表述一致。
- 阶段归属正确：无 P1/P3 断言混入；T-006/T-014 的 P1 部分、T-409/T-414~T-418 的 P3 部分均未进入 21 条。
- 前置授权均已记录为 `B1-01/B1-02 实施授权`，不构成任何自动授权。
- **未发现编号重复或统计遗漏。** 21 条中 18 条为 B1-02 上下文/registry/连接池/TTL 机制测试，仅 T-025、T-027（及拆分后的 T-014 B1 子项）提供表级 DIRECT 证据——这是 D-09 的成立依据，主决策文件 2A.7 已如实记录。
- 近似重复提示（Low，见 F-09）：T-004"连接池复用：归还连接后无残留上下文"（计划 L15）与 T-413"连接池会话 A 打开并归还，会话 B 复用同 backend → 0 行"（计划 L691）断言高度重叠，建议实施设计阶段明确二者边界，本轮不改编号。

## 6. 第一批 9 表 DIRECT 缺口复核

以 004 JSON `direct_tables` 字段独立重算（仅统计 B1 YES/REVIEW）：

| 表 | DIRECT 证据（B1 候选） | SHARED 覆盖 | 缺口结论 |
|---|---|---|---|
| companies | 无 | T-001/T-009/T-010/T-011 等 | DIRECT=0 |
| users | 无 | 同上 | DIRECT=0 |
| roles | 无 | 同上 | DIRECT=0 |
| permissions | 无 | 同上 | DIRECT=0 |
| role_permissions | 无 | 同上 | DIRECT=0 |
| project_groups | 无 | 同上 | DIRECT=0 |
| projects | T-014（拆分后 B1 部分） | 同上 | 部分 DIRECT |
| project_teams | T-025、T-026（条件） | 同上 | 部分 DIRECT |
| user_roles | T-026（条件）、T-027 | 同上 | 部分 DIRECT |

- 六张 DIRECT=0、三张部分 DIRECT 的口径与 `GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` §1 完全一致，主决策文件 2A.7 与 D-09 引用准确。
- DIRECT / SHARED / REFERENCE / STATIC 四类证据未混用：矩阵对 T-404 等明确标注"B1 共享安全机制，非 DIRECT"，T-251/T-398 标注为静态审计且 `PG=NO`，未升级为逐表覆盖。
- 补测建议充分性：缺口报告已为 9 张表逐一列出核心不变量与建议 DIRECT 断言（含 companies 自读 RLS、user_roles 五列 `NULLS NOT DISTINCT` 唯一键、project_teams 有效任职唯一性与 role_id 复合 FK），覆盖范围足以暴露缺口。**但** `project_teams` 的建议断言依赖 `role_id`，受第 8 节冲突阻断（见 F-01）。
- 格式瑕疵（Low，见 F-05）：主决策文件 2A.7 L449~L451 三行均标注"部分 DIRECT（3 张）"，与行内仅列一张表不符。

## 7. T-013 专项审计

| 检查项 | 结果 | 证据 |
|---|---|---|
| T-013-STATIC 是否严格限定静态 | 是：不连接 PostgreSQL、不得宣称空库建表成功、不得冒充真实 PG 测试 | 主决策文件 2A.5 L422；矩阵 §1.1 L63 |
| T-013-PG 是否严格限定真实 PG 16 | 是：PostgreSQL 16、独立空白隔离库、须 B1 与数据库实施授权 | 2A.5 L423；矩阵 §1.1 L64 |
| 是否存在静态 PASS 被误认为真实建表成功 | 未发现；多处显式否定 | 2A.5、2A.10 L484、缺口报告与审议总报告 §6 |
| 是否保留正式编号与 452 统计 | 是：T-013 仍为正式编号，两个子项明确不计入 452/27 | 2A.5 L425；矩阵 L63~L64 |
| PG 子项授权前置是否明确 | 是：须等待 B1 与数据库实施授权 | 2A.5 L423；D-13 技术建议 L504 |
| 是否创建数据库/执行 DDL | 未执行；本轮仅只读 | 本审计未运行任何 SQL |

原始断言佐证：测试计划 L29（`T-13`）"每个 FK 的目标唯一键存在（DDL 静态核验 + 空库建表成功）"确为混合性质，拆分建议有据。

## 8. `project_teams.role_id` 冲突分析（直接对比 04 与 05）

| 文档 | 位置 | 实际内容 |
|---|---|---|
| 05 数据字典 | §3.6 L112~L118 | L115 字段：`tenant_id、project_id、user_id、joined_at、left_at NULL、is_owner boolean`——**无 `role_id`**；L116 外键仅 `(tenant_id, project_id)→projects`、`(tenant_id, user_id)→users`——**无 roles 外键** |
| 04 数据库设计 | §6.5 L2700 | `project_teams (tenant_id, role_id) → roles (tenant_id, id)`，目标 `UNIQUE (tenant_id, id)` |
| 04 数据库设计 | FK 结论表 L2767 | `FK-05 project_teams(tenant_id,role_id)→roles`，NULL 语义 `NOT NULL`，结论标注 **DESIGN_PASS** |
| 06 RBAC 权限矩阵 | L28~L39 | 明确"`project_teams` 负责任职、`user_roles` 负责角色授权"；L39 离项撤权通过 `user_roles.revoked_at` 终止，**未要求 `project_teams.role_id`** |

**冲突性质：** 04 将 `role_id` 作为 `project_teams` 的 `NOT NULL` 复合外键并判定 DESIGN_PASS；05 与 06 的字段清单、外键清单与撤权语义均不需要该列。三者不可同时为真。

**影响范围：**

1. 若按 05 建表，FK-05 无法创建（源列不存在），04 的 DESIGN_PASS 结论失去支撑；
2. 若按 04 建表，05 §3.6 字段清单不完整，`T-013-STATIC` 的"设计文档一致性"核验目标自相矛盾；
3. SCOPE-OPEN-05 冻结的第一批 9 表包含 `project_teams`，故 9 表 DDL 定稿被阻断；
4. T-026（离项撤权）的可执行定义取决于撤权由 `user_roles` 承担（05 L118、06 L39）还是由 `project_teams.role_id` 承担（04 FK-05）；
5. 缺口报告 §2 对 `project_teams` 的建议断言假设"复合 FK 指向 projects、users、roles"，同样受该冲突影响。

**必须完成的修订（不在本轮执行）：** 由负责人选择方向后统一三份文档——(a) 删除 04 的 FK-05 与 `role_id`，与 05/06 的 user_roles 撤权模型一致；或 (b) 在 05 §3.6 增补 `role_id` 并在 06 增补任职-角色一致性规则。两种方向均须同步更新 04 §6.5、FK 结论表、05 §3.6、06 §2 及缺口报告对应断言。

**主决策文件当前表述的不足（F-01，Medium）：** D-10（L501）与 2A.9（L466~L468）仅对比 04 §6.5 与 05 §3.6，未纳入 06 的撤权语义证据，也未说明"撤权依赖 `role_id`"这一说法在 06 中并无直接支撑，影响分析不完整。

## 9. SCOPE 与 PD-15 决策依赖

| 项 | 技术决定 | 负责人签署 | CLOSED | 与本决策包的依赖 |
|---|---|---|---|---|
| SCOPE-OPEN-01 `user_roles.supplier_id` | 已作出（主文件 L121、§3.1） | 待签署 | 非 CLOSED | 影响 user_roles 唯一键 DIRECT 测试设计（D-09） |
| SCOPE-OPEN-02 `companies` RLS | 已作出（L122、§3.2） | 待签署 | 非 CLOSED | 影响 companies DIRECT=0 补测（D-09） |
| SCOPE-OPEN-05 第一批 9 表冻结 | 已作出（L125、§3.5） | 待签署 | 非 CLOSED | T-014 拆分后 B1 子项前置（矩阵 §1 L29）；D-11 |
| PD-15 库存表项目级 RLS | 已作出（L126、§4） | 待签署 | 非 CLOSED | T-399/T-409/T-416/T-417/T-418 的 P3 部分前置 |

- 四类状态（技术决定 / 负责人签署 / Gate 状态 / 实施授权）在全部文件中严格区分，未因技术决定已作出而自动 CLOSED。
- 未发现任何文件把 SCOPE-OPEN 或 PD-15 写成 CLOSED；主文件共 33 处 `CLOSED` 均为"非 CLOSED"或否定式表述。
- 依赖缺口（F-03，Medium）：决策表 D-05 未记录 T-014→SCOPE-OPEN-05、T-399/T-409/T-416~418→PD-15；D-02 未记录依赖 D-01 与 D-11；D-07 未记录依赖 AUDIT-01 范围签署。这些前置仅存在于矩阵"前置条件/未决决策"列与 2A.3.1（仅覆盖 3 条条件候选）。

## 10. 授权边界一致性

| 边界 | 主决策文件 | 审议总报告 | 审议清单 | 矩阵 | 27YES | 8REVIEW | 缺口报告 | 结果 JSON |
|---|---|---|---|---|---|---|---|---|
| GD-06 = DEFER | ✓（L119、L670、2A.12、§10.4） | ✓ §7 | ✓ | 未声明 | 未声明 | 未声明 | 未声明 | ✓ `REQUIRED_STATUS` |
| GD-07 = HOLD | ✓ | ✓ | ✓ | — | — | ✓ | — | ✓ |
| Design Gate / G0 = HOLD | ✓ | ✓ | ✓ | — | — | — | — | ✓ |
| B1/B2/B3 = NOT AUTHORIZED | ✓ | ✓ | ✓ | 部分（"不是实施授权"） | 部分 | — | — | ✓ |
| ORM/Alembic = NOT AUTHORIZED | ✓ | ✓ | ✓ | — | — | — | — | ✓ |
| DDL/DML = NOT AUTHORIZED | ✓ | ✓ | ✓ | — | — | — | — | ✓ |
| 452 条 = NOT TESTED | ✓ | ✓ | ✓ | — | — | — | — | ✓ |

- 主决策文件与候选审议总报告、审议清单、结果 JSON 的边界声明完全一致，无一处把候选范围接受表述为实施授权。
- 452 条 NOT TESTED 独立复核：004 JSON `exec_status` 唯一值为 `NOT TESTED`；测试计划末尾统计行为 0 执行、452 NOT TESTED。
- 未发现业务数据库表、ORM、Alembic 迁移被描述为已存在；`apps/api/alembic/versions/` 与 `app/modules/` 本轮未改动。
- 表述覆盖缺口（F-08，Low）：矩阵、27YES 审议、缺口报告未复述 GD-06/GD-07/G0/B1 的完整状态行，仅有"不是实施授权/不冻结子集"的等效表述。属可读性风险，不构成状态不一致。

## 11. 发现的问题与严重程度

| 编号 | 严重度 | 问题 | 文件与位置 | 实际证据 | 建议 |
|---|---|---|---|---|---|
| F-01 | **Medium** | `project_teams.role_id` 冲突影响分析不完整，未纳入 06 的撤权语义与 05 §3.6 L118 | `CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` D-10 L501、2A.9 L464~L468 | 05 L115 无 `role_id`、L116 无 roles 外键；04 L2700/L2767 要求 `NOT NULL` FK 且标 DESIGN_PASS；06 L28~L39 撤权由 `user_roles.revoked_at` 承担 | 签署前在 D-10 增补 06 L28~L39 证据与"影响范围第 4/5 条"，明确需统一 04/05/06 三份文档；不在本轮修改设计 |
| F-02 | **Medium** | "方案 A 待审议"与"AUDIT-D1 APPROVED（方案 A）"并存，易被误读为方案 A 本身未批准 | 矩阵 §1 T-451 行（未决决策列）；8REVIEW L27；主文件 2A.8 L459、D-07 L498 | `CP_AUDIT_ROLE_ACCESS_DECISION.md` L3、L24：方案 A 已批准、方案 B NOT APPROVED | 在 D-07/2A.8 明确区分"方案 A 设计决策已批准"与"T-451 测试是否纳入 B1 候选范围待审议" |
| F-03 | **Medium** | 决策间前置依赖未在决策表中显式化 | 主文件 D-02 L493、D-05 L496、D-07 L498 | 矩阵 §1 前置列：T-014→SCOPE-OPEN-05；T-399/T-409/T-416~418→PD-15 未签署；T-451→AUDIT-01 范围签署 | 增加"决策依赖顺序"小节，明确 D-02 依赖 D-01/D-11、D-04 依赖 D-10、D-05 依赖 D-11/PD-15、D-07 依赖 AUDIT-01 范围签署 |
| F-04 | Low | 6.1 汇总表与 8.10 自检仍保留"先完成 452 条测试映射"旧口径，与 L119 已加注不一致 | 主文件 L670、L737 | L119 已加"映射已于 2026-12-12 完成"括注，L670/L737 无 | 统一加注，避免读者误判映射未完成 |
| F-05 | Low | 2A.7 表格三行均标"部分 DIRECT（3 张）" | 主文件 L449~L451 | 每行仅列一张表 | 合并为一行或改为"部分 DIRECT（1/3）"逐表标注 |
| F-06 | Low | 编号归一化差异：计划用 `T-01`~`T-99`（99 行两位编号），决策文件与 004 用 `T-001`~`T-099` | 测试计划 L12~L15 等；004 `plan_row_id=T-01` | 计划中三位编号行不存在，实际只有两位编号 `T-01`（004 的 `plan_row_id` 亦为 `T-01`） | 在决策包增加"编号对照说明"，或引用时同时给出计划行号 |
| F-07 | Low | 计划早期 99 条为 3 列表（无阶段/真实 PG/执行状态列），后期为 11 列表 | 测试计划 L10~L11 vs L683/L691 | 早期表头仅"编号/测试/关键断言" | 在审计与决策材料中注明早期条目阶段归属来自 004 归一化，不是计划原文列 |
| F-08 | Low | 矩阵/27YES/缺口报告缺少完整状态边界声明块 | 各文件文件头 | 矩阵 L5、27YES L7 仅"不是实施授权/不冻结" | 证据文件不改；在决策包引用处补一句"上述文件状态边界以本文件 2A.12 为准" |
| F-09 | Low | T-004 与 T-413 断言高度重叠（连接池上下文残留） | 计划 L15、L691；矩阵 T-004/T-413 | T-04"归还连接后无残留上下文"；T-413"会话 B 复用同 backend → 0 行" | 实施设计阶段明确边界，本轮不改编号、不合并 |
| F-10 | 观察项 | `audit_logs`、`idempotency_records` 无任何 B1 候选测试（仅 4 条 NO 提及 audit_logs） | 004 JSON 全量检索 | `direct_tables`/`shared_tables`/`reference_tables` 均无这两张表 | 二/三批实施前须为 SCOPE-OPEN-03/04 补测；不影响当前 B1 范围 |

未发现 High 级或 FAIL 级问题：无伪造签名、无自动 CLOSED、无状态变更、无实施授权、无证据文件被覆盖、无 452 条被标记通过。

## 12. 是否具备负责人正式签署条件

**结论：CONDITIONAL PASS。**

可进入负责人审议的依据：

1. D-01~D-13 共 13 项全部纳入唯一主决策文件，12 栏结构完整，负责人五栏全为 `待填写`，无代选、代签、代填日期；
2. 27 YES = 21/3/3、36 主矩阵 SPLIT=7、452=27+8+417、全部 NOT TESTED 四处统计与 004 JSON 独立重算一致；
3. 21 条真实 PG 候选编号、阶段、前置授权、共享机制归属与矩阵/004 一致，无重复、无 P1/P3 混入；
4. 9 表 DIRECT 缺口口径（6 张 DIRECT=0、3 张部分）准确，四类证据未混用；
5. T-013 静态/PG 拆分边界严格，未产生新增正式编号，未把静态结果冒充 PG PASS；
6. 授权边界（GD-06 DEFER、GD-07 HOLD、G0 HOLD、B1/B2/B3、ORM/Alembic、DDL/DML NOT AUTHORIZED、452 NOT TESTED）在主文件与证据文件一致；
7. FIX-004 结果 JSON 内容与主文件 2A.10 逐字段一致，边界表述正确。

须在签署前解决的条件：

- **C-1（对应 F-01）：** 在 D-10 与 2A.9 补齐 06 撤权语义证据与三文档影响范围，使负责人明确知悉 `role_id` 冲突的完整影响，再作决定。
- **C-2（对应 F-02）：** 澄清"方案 A 已批准（AUDIT-D1）"与"T-451 测试范围待审议"的区别，避免 D-07 被误读为重新批准方案 A 或 T-451 已自动 YES。
- **C-3（对应 F-03）：** 在决策表中显式化跨决策前置依赖（D-02→D-01/D-11；D-04→D-10；D-05→D-11/PD-15；D-07→AUDIT-01 范围签署），避免负责人作出无法执行的决定组合。

F-04~F-10 为 Low 级或观察项，不阻断签署，可在同一次材料修订中一并处理。

## 13. 下一阶段建议

1. 由项目负责人决定是否授权一次**材料补正**（仅修改主决策文件的 D-10、2A.9、2A.8、D-07、D-02、D-05 及 2A.7 表格），完成 C-1~C-3 与 F-04~F-05；不得修改任何证据文件、004 JSON、原始测试计划或设计文档。
2. 材料补正后由独立技术负责人重新复核，再进入负责人逐项签署。
3. `project_teams.role_id` 方向选择须单独作为设计修订决策，选定后在 Design Gate 前统一 04/05/06 三份文档，并在缺口报告中同步调整 `project_teams` 的 DIRECT 断言。
4. 保持全部状态不变：GD-06 DEFER、GD-07 HOLD、Design Gate / G0 HOLD、B1/B2/B3 NOT AUTHORIZED、ORM/Alembic NOT AUTHORIZED、DDL/DML NOT AUTHORIZED、452 条 NOT TESTED、业务表/ORM/迁移 0/0/0。
5. 本轮审计结束后停止，不进入 B1 实施，不创建数据库、不执行 DDL/DML、不创建 ORM 或 Alembic 迁移。

---

**审计声明：** 本报告为只读审计结论，仅新增本文件，未修改任何既有文件。CONDITIONAL PASS 不代表项目负责人已签署，不代表 Design Gate PASS，不代表 B1 授权。
