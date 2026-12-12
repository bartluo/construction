# GD-06 F-01 剩余语义问题修正报告 002

> 任务编号：`CONSTRUCTION-GD06-F01-SEMANTIC-CORRECTION-002`
> 依据：第二轮独立审计结论 **CONDITIONAL PASS**（F-02、F-03、F-04、F-05 已通过；F-01 尚存问题 A、问题 B）
> 本轮性质：文档材料补正。**不是**数据库设计实施，**不是**项目负责人决策，**不是** B1 实施任务；未将材料补正解释为 PASS 或实施授权。
> 唯一修改的既有文件：`docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md`

---

## 1. 修改前完整 HEAD

| 项 | 值 |
|---|---|
| 修改前本地 HEAD | `474d8d466c3875f715cf135e610b0789634718dc` |
| 修改前 `origin/main` | `474d8d466c3875f715cf135e610b0789634718dc` |
| 授权基线 | `474d8d466c3875f715cf135e610b0789634718dc`（与本轮授权基线完全一致） |
| 基线核对命令 | `git fetch origin main`；`git rev-parse HEAD`；`git rev-parse origin/main`；`git status --short --branch` |
| 基线核对结果 | 本地 HEAD 与 `origin/main` 一致（`## main...origin/main`，无分歧），工作区 clean，无新增远程提交，无需检查新增提交差异 |

## 2. 修改后主决策文件提交 SHA

| 项 | 值 |
|---|---|
| 提交 SHA（完整） | `be0c89cc84b281b2b092550114190a0b90dd70e4` |
| 父提交 | `474d8d466c3875f715cf135e610b0789634718dc` |
| 提交信息 | `docs(decision): correct t-026 revocation semantics and role_id option comparison` |
| 变更统计 | 1 file changed，59 insertions(+)，22 deletions(-) |
| 变更文件 | 仅 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` |

## 3. 报告文件提交 SHA

| 项 | 值 |
|---|---|
| 报告文件 | `docs/audit/20261212/GD06_F01_SEMANTIC_CORRECTION_002.md`（本轮新增） |
| 报告提交 | 紧随 `be0c89cc84b281b2b092550114190a0b90dd70e4` 的独立第二笔提交，仅新增本文件 |
| 报告提交 SHA | 因本文件与该提交同体，无法自引用；完整 SHA 见交付回执与 `git log -1 --format=%H` |

## 4. 唯一修改的既有文件

| 项 | 内容 |
|---|---|
| 修改的既有文件 | `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` |
| 是否唯一 | 是。`git status --short` 仅显示该文件 `M`；`git diff --stat` 仅 1 个文件 |
| 新增文件 | 本报告（交付要求） |
| 其他既有文件 | 0 个 |

## 5. FIX-01A～FIX-01D 逐项修复内容

### FIX-01A：修正 T-026 语义

**修改位置：** 2A.9（标题、开篇两问题区分、2A.9.1 证据表新增 05 §3.6.1 与 `T-26` 原始断言两行、2A.9.2 新增“问题二：离项撤权机制”、2A.9.3 影响分析第 3 项、证据行）、D-04 决策行、6.1 D-04 行、2A.13 D-04 行。

**修复要点：**

1. 2A.9 开篇明确区分两个问题：问题一 = `project_teams.role_id` 字段与复合外键的一致性；问题二 = `project_teams.left_at` 置位触发 `trg_pt_leave_revoke`，将 `user_roles.revoked_at` 置为当前时间的离项撤权机制。
2. 明确 T-026 的撤权机制由 **05 §3.6.1** 与 **06 §2 第 4 条**定义（数据库层触发器强制，不只依赖 API 层）。
3. 明确 `project_teams.role_id` **不是**撤权机制（2A.9.2 表中“与 `role_id` 的关系：无。撤权不读取、不依赖、不写入 `project_teams.role_id`”）。
4. 明确 `role_id` 冲突阻碍的是 `project_teams` 表结构与第一批 9 表 DDL 定稿，从而阻碍 T-026 的真实 PG 执行前置条件。
5. 删除原“取决于撤权由 `revoked_at` 还是由 `role_id` 承担”的表述，改为“不得把撤权机制描述为 `role_id` 与 `revoked_at` 的二选一”（否定式表述）。
6. 明确 T-026 是否保留条件候选，以整体设计一致性与真实 PG 执行前置条件为依据。

### FIX-01B：完善方案 A / 方案 B 比较

**修改位置：** 2A.9.4（方案对照表重写 + 新增“方案 B 尚未解决的设计问题”7 项表）、D-10 决策行、6.1 D-10 行。

**方案 A（删除）新增说明：**

- 需**撤销 FK-05 当前的 `DESIGN_PASS` 结论**并记录撤销理由；
- 需重新核对 04 §6.5 复合外键清单与 FK 结论表；
- 需重新核对第一批 9 表 DIRECT 覆盖矩阵（含缺口报告对 `project_teams` 的断言）；
- 明确“**不代表项目负责人已经批准**”。

**方案 B（保留）新增说明：**

- 明确“05 增加字段和外键**还不够**”；
- 必须明确 `project_teams` 与 `user_roles` 的角色基数关系；
- 必须明确离项后历史记录与 `role_id` 的保留语义；
- 必须明确与 `user_roles.revoked_at` 的一致性规则；
- 必须重新评估 FK-05 的 `NOT NULL` 约束与 `DESIGN_PASS`；
- 明确标注“**需要补充设计论证**”，未宣称方案 B 完整可实施。

**方案 B 的 7 项未决问题（全部标记为待补充设计证据/论证，未推断答案）：**

| # | 问题 | 标记 |
|---|---|---|
| 1 | 一个成员是否允许在同一项目同时拥有多个角色（授权层唯一键含 `role_id`，`project_teams` 侧无规定） | 待补充设计证据 |
| 2 | 若允许多角色，单个 `project_teams.role_id` 如何对应多条 `user_roles` 记录 | 待补充设计证据 |
| 3 | 若只允许一个角色，是否改变现有 RBAC 模型（属模型变更） | 待补充设计证据（且属设计变更） |
| 4 | 离项后 `project_teams` 历史记录保留，`role_id` 是否继续保留 | 待补充设计证据 |
| 5 | `user_roles.revoked_at` 如何与 `project_teams` 历史字段保持一致 | 待补充设计证据 |
| 6 | 方案 B 是否需要改变 FK-05 的 NULL 语义 | 待补充设计论证 |
| 7 | 方案 B 是否引入新的数据一致性或迁移问题（历史行回填、映射、触发器职责边界） | 待补充设计论证 |

**未选择方案：** 本轮未选择 A 或 B，未把任一技术建议表述为负责人决定。

### FIX-01C：修正决策依赖关系

**修改位置：** 2A.13 D-04 依赖行、D-04 决策行、6.1 D-04 行。

- D-04 对 D-10 的依赖已准确限定为：**T-026 的整体设计一致性与 DDL 前置条件**（真实 PG 执行需要可确定的 `project_teams` 表结构，其定稿依赖 D-10 的字段与外键方向决定）。
- 明确 **T-026 的撤权机制不依赖 D-10**。
- 明确 **T-251、T-398 的原有前置条件与 `role_id` 冲突无关，不绑定到 D-10**，按各自原有前置条件处理。

### FIX-01D：统一引用和状态

**核对范围与结果：**

| 位置 | 核对结论 |
|---|---|
| 2A.9 | 两个问题分节表述；撤权机制独立；方案 A/B 未获批；方案 B 标注待补充论证 |
| 2A.9.3 影响分析 | 第 3 项改为“撤权机制不受影响，受影响的是表结构与 DDL 前置”，与 2A.9.2 一致 |
| D-04（2A.11） | 技术建议、备选决定、决策理由、证据文件四处同步，含“不得把撤权机制表述为二选一” |
| D-10（2A.11） | 明确“该冲突是表结构与 DDL 定稿问题，不是撤权机制问题”；方案 A 含 DESIGN_PASS 撤销；方案 B 含角色基数与历史语义待补 |
| 2A.13 | D-04 依赖范围收窄并写明不绑定项 |
| 6.1 汇总表 | D-04、D-10 两行与 2A.11 表述一致，负责人栏仍全部 `待填写` |
| 第 8 节自检 | 第 21 项更新；新增第 26 项（本轮语义修正）与第 27 项（跨节一致性） |
| 第 9 节边界声明 | 新增本轮只改本文件指定章节、未选方案、未改设计文档、未变授权与签署状态的说明 |

未出现相互矛盾的表述；全文已无“撤权取决于 `role_id` 或 `revoked_at`”的肯定式表述（“二选一”仅出现在 4 处否定句式中）。

## 6. T-026 原始断言与 05/06 撤权机制的证据对应关系

| 证据来源 | 位置 | 原文/事实 | 对应关系 |
|---|---|---|---|
| 原始测试计划 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` 第 52 行 `T-26` | “**离项撤销项目角色（Round 3 新增）**：left_at 置位后项目角色立即失效（触发器）” | 原始断言即指向触发器，未涉及 `role_id` |
| 05 数据字典 | §3.6 `project_teams` | 职责为项目任职/成员关系权威；字段含 `left_at NULL`；唯一索引 `uq_pt_active ... WHERE left_at IS NULL`；生命周期“离项保留历史记录（left_at 非空），不删除” | 提供撤权触发点 `left_at` 与历史保留语义 |
| 05 数据字典 | §3.6.1 `user_roles` | 项目角色行必须存在 `left_at IS NULL` 的有效任职；`trg_user_roles_active_membership` 在 INSERT/UPDATE 校验；`left_at` 由 NULL→非空时触发 `trg_pt_leave_revoke`，将该用户该项目下未撤销的项目角色 `revoked_at` 置为当前时间（角色立即失效）；“不得只依赖 API 层检查” | 撤权机制的唯一权威定义（触发器 + `revoked_at`） |
| 06 RBAC 权限矩阵 | §2 权威规则 4 | “用户离开项目：`project_teams.left_at` 置为非空，同时终止该项目下全部项目角色（`user_roles.revoked_at` 置为当前时间，历史保留）” | 与 05 §3.6.1 一致，无 `role_id` 参与 |
| 04 数据库设计 | §6.5 与 FK 结论表 | `project_teams(tenant_id, role_id)→roles`，`NOT NULL`，`DESIGN_PASS` | 与 05/06 冲突的是字段与外键定义，不是撤权路径 |

**结论：** T-026 的撤权机制有唯一、完整、可执行的既有定义（`left_at` → `trg_pt_leave_revoke` → `user_roles.revoked_at`，历史保留），与 `project_teams.role_id` 无关。`role_id` 冲突只影响表结构与 DDL 定稿，进而影响 T-026 的真实 PG 执行前置条件。

## 7. 方案 A / 方案 B 的完整差异与未决事项

| 维度 | 方案 A（删除） | 方案 B（保留） |
|---|---|---|
| 字段与 FK | 删除 04 §6.5 的 `project_teams(tenant_id, role_id)→roles` 行及 FK-05 | 保留 `role_id`，05 §3.6 补字段与复合外键 |
| FK-05 结论 | 必须**撤销 `DESIGN_PASS`** 并记录理由 | 必须**重新评估** `NOT NULL` 与 `DESIGN_PASS` 是否成立 |
| 需重新核对的清单 | 04 复合外键清单、FK 结论表、第一批 9 表 DIRECT 覆盖矩阵（含缺口报告断言） | 同上，另加 05 字段/外键清单、06 一致性规则、缺口报告断言 |
| 与现有 05/06 模型 | 一致（任职与授权分离；撤权经触发器置 `revoked_at`） | 需新增一致性规则，可能与 05 §3.6.1 唯一键允许多角色的口径冲突 |
| 角色基数问题 | 不涉及 | **未决**（问题 1~3，待补充设计证据） |
| 离项历史语义 | 不涉及 | **未决**（问题 4~5，待补充设计证据） |
| NULL 语义与迁移 | 不涉及 | **未决**（问题 6~7，待补充设计论证） |
| 当前状态 | 未获批 | 未获批；现有证据不足，标注“需要补充设计论证” |
| 本轮是否选择 | 否 | 否 |

## 8. D-04 / D-10 / 2A.13 / 6.1 的一致性核对

| 核对点 | 2A.9 | D-04（2A.11） | D-10（2A.11） | 2A.13 | 6.1 汇总 | 第 8 节 |
|---|---|---|---|---|---|---|
| `role_id` 冲突 = 字段/外键问题 | 是（2A.9.1） | 是（仅影响整体设计与 DDL 前置） | 是（明确“不是撤权机制问题”） | 是 | 是 | 是（第 26 项） |
| 撤权机制 = `left_at`→触发器→`revoked_at` | 是（2A.9.2） | 是 | 是 | 是 | 是 | 是 |
| T-026 撤权机制不依赖 D-10 | 是 | 是 | — | 是（明确“不依赖”） | 是 | 是（第 27 项） |
| T-026 整体设计/DDL 前置依赖 D-10 | 是 | 是 | 是 | 是 | 是 | 是 |
| T-251/T-398 不绑定 `role_id` 冲突 | — | 是 | — | 是 | 是 | 是（第 27 项） |
| 方案 A 需撤销 DESIGN_PASS 并重新核对 | 是 | — | 是 | — | 是 | 是（第 26 项） |
| 方案 B 需补充设计论证、不得宣称可行 | 是 | — | 是 | — | 是 | 是（第 26 项） |
| 两方案均未获批、未代选 | 是 | 是 | 是 | — | 是 | 是 |

核对结果：一致，无相互矛盾表述。

## 9. 负责人签署栏未被填写的证明

| 检查项 | 结果 |
|---|---|
| 2A.11 D-01~D-13 | 13/13 项在位；“项目负责人决定、决定类型、决定理由（负责人）、决定日期、项目负责人签署”全部 `待填写`，签署状态为“待负责人填写与签署（未签署）” |
| 6.1 签署汇总表 | GD-01~GD-07、SCOPE-OPEN-01~05、PD-15、D-01~D-13 全部保留，负责人栏 `待填写` / `待签署` / `待选择` |
| 全文 `待填写` 计数 | 215 处，与修改前一致（未新增、未减少） |
| 是否出现负责人姓名/签名/决定日期 | 未出现（本轮新增文本均为技术建议、证据说明或否定性约束） |
| 是否代选决定类型 | 未代选 |

## 10. GD-06 / GD-07 / G0 / B1-B3 状态核对

| 项 | 状态 | 本轮是否改变 |
|---|---|---|
| GD-06 | `DEFER`（不冻结子集） | 否 |
| GD-07 | `HOLD`（独立 Gate 复核前不得 PASS） | 否 |
| G0 | `HOLD` | 否 |
| Design Gate | `HOLD` | 否 |
| B1 | `NOT AUTHORIZED` | 否 |
| B2 | `NOT AUTHORIZED` | 否 |
| B3 | `NOT AUTHORIZED` | 否 |
| ORM / Alembic | `NOT AUTHORIZED` | 否 |
| DDL / DML | `NOT AUTHORIZED` | 否 |
| SCOPE-OPEN-01~05、PD-15 | 技术决定已作出、负责人签署待定、非 CLOSED | 否 |
| CONDITIONAL PASS | 仍为 CONDITIONAL PASS，未升级为 PASS | 否 |

## 11. 452 条仍为 0 执行、452 NOT TESTED 声明

本轮**未执行任何测试**：452 条测试仍为 **0 执行、0 通过、0 失败、0 跳过、452 NOT TESTED**；未连接 PostgreSQL，未创建数据库，未执行 DDL/DML，未创建 ORM 或 Alembic 迁移。2A.9 新增内容仅引用既有断言文本，未改变任何测试执行状态。

## 12. 禁止项未被触碰的文件清单

`git status --short` 与两笔提交的 `git show --stat` 均只涉及主决策文件与本报告。以下文件**未修改**：

| 类别 | 文件 | 状态 |
|---|---|---|
| 数据库设计 | `docs/engineering/04_DATABASE_DESIGN.md` | 未修改 |
| 数据字典 | `docs/engineering/05_DATA_DICTIONARY.md` | 未修改 |
| RBAC 矩阵 | `docs/engineering/06_RBAC_PERMISSION_MATRIX.md` | 未修改 |
| 原始测试计划 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md` | 未修改 |
| 004 JSON | `docs/audit/20261207/tools/gd06_tests_mapped_004.json` | 未修改 |
| 候选范围矩阵 | `docs/audit/20261212/GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` | 未修改 |
| 候选审议与缺口证据 | `GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md`、`GD06_B1_27_YES_TESTS_REVIEW_001.md`、`GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md`、`GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md`、`GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md` | 未修改 |
| 历史审计报告 | `docs/audit/20261212/*`（含 `GD06_OWNER_DECISION_PRE_SIGNATURE_AUDIT_001.md`、`GD06_OWNER_DECISION_PACK_MATERIAL_CORRECTION_001.md`）与 `docs/audit/20261207/*` | 未修改 |
| 校验器与结果 | `tools/gd06_b1_scope_review_validator_v1.py`、`..._result.json` | 未修改（未重跑，避免覆盖结果 JSON） |
| 业务源码 / 迁移 | `apps/**`、`apps/api/alembic/versions/**` | 未修改 |

## 13. `git diff --check` 与 Markdown 表格格式检查结果

| 检查 | 命令 / 方法 | 结果 |
|---|---|---|
| 空白错误检查 | `git diff --check` | 无输出，exit 0（无空白错误） |
| Markdown 表格列数一致性 | 脚本遍历全文表格，逐行比对表头 `\|` 数量 | `bad table rows: []`（无列数不匹配） |
| 负责人栏计数 | 全文 `待填写` 计数 | 215（与修改前一致） |
| 残留旧口径检查 | 检索“撤权…role_id”“取决于”等关键词 | 无肯定式“撤权取决于 role_id”；“二选一”仅出现在 4 处否定句式 |
| 待补充标记检查 | 检索“待补充设计” | 9 处（覆盖方案 B 的 7 项未决问题及其引用） |

---

## 自检结论

| # | 检查项 | 结果 |
|---|---|---|
| 1 | 修改前完整 HEAD 已记录且与授权基线一致 | 通过 |
| 2 | 主决策文件提交 SHA 已记录 | 通过 |
| 3 | 报告提交单独一笔 | 通过 |
| 4 | 唯一修改的既有文件正确 | 通过 |
| 5 | FIX-01A 完成 | 通过 |
| 6 | FIX-01B 完成（含 7 项未决标记） | 通过 |
| 7 | FIX-01C 完成 | 通过 |
| 8 | FIX-01D 完成（六处一致） | 通过 |
| 9 | 未选择方案 A 或 B | 通过 |
| 10 | 未修改任何设计文档与证据文件 | 通过 |
| 11 | 未填写负责人栏、未代签 | 通过 |
| 12 | 状态（GD-06/07、G0、B1-B3、452）未变 | 通过 |
| 13 | 未新增任何实施授权 | 通过 |

**本轮没有改变任何实施授权**：B1/B2/B3、ORM/Alembic、DDL/DML 仍为 `NOT AUTHORIZED`；GD-06 `DEFER`、GD-07 `HOLD`、G0 `HOLD` 未变；452 条测试仍 `NOT TESTED`；未进入项目负责人正式签署阶段。本轮到此停止，等待第二轮独立审计复核。
