# GD06 B1 候选范围独立审议总报告 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001；修正任务：GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-001
> 审议性质：004 版测试映射完成后的 B1 候选范围独立技术审议；本轮只修正 T-013 测试性质
> 项目状态：GD-06 DEFER；GD-07 HOLD；Design Gate / G0 HOLD；B1/B2/B3 NOT AUTHORIZED  
> 本报告不是实施授权、不是 Design Gate PASS、不是测试执行结果、不冻结最终 B1 测试子集。

## 1. 远程基线与输入核验

- 仓库：`https://github.com/bartluo/construction.git`
- 分支：`main`
- 上一轮审议基线 commit：`eee59a313d9349b961f30689f963fd741aa58535`
- 本轮修正基线及当前远程 `main` HEAD：`8c0cedfa32e5646784c03399a41467a3659113d1`
- 本轮开始时重新执行 `git fetch origin main` 后核验：
  - 本地 `HEAD` = `8c0cedfa32e5646784c03399a41467a3659113d1`
  - `origin/main` = `8c0cedfa32e5646784c03399a41467a3659113d1`
  - `eee59a313d9349b961f30689f963fd741aa58535` 至 `8c0cedfa32e5646784c03399a41467a3659113d1` 的新增提交为 `docs(audit): add GD-06 B1 candidate scope review 001`，差异仅限 `docs/audit/20261212/` 新增审议文件；004 映射与核心工程文档未变。
  - 本轮修正开始前工作树无与本轮无关变更。
- 审议以远程 `main` 实际文件内容为准，未采用此前 WorkBuddy 自述报告作为事实来源。
- 本轮只修正测试性质，不改变 004 映射、452 条 YES/REVIEW/NO 统计、原始测试计划或项目状态边界。

## 2. 004 JSON 独立重算结果

从 `docs/audit/20261207/tools/gd06_tests_mapped_004.json` 直接重算，未复制报告统计：

| 项 | 重算结果 |
|---|---|
| 测试总数 | 452 |
| 编号完整性 | T-001 至 T-452 连续，无缺失、无重复 |
| B1 YES | 27 |
| B1 REVIEW | 8 |
| B1 NO | 417 |
| YES 中真实 PostgreSQL 测试 | 23 |
| YES 中静态检查 | 4，T-013、T-251、T-398、T-399 |
| REVIEW 清单 | T-006、T-409、T-414、T-415、T-416、T-417、T-418、T-451 |
| 执行状态 | 452 条全部 NOT TESTED |
| 第一批 DIRECT=0 | companies、users、roles、permissions、role_permissions、project_groups |
| 已有 DIRECT | projects T-014；project_teams T-025、T-026；user_roles T-026、T-027 |

重算结果与任务给定 004 基线一致。重算脚本为临时只读脚本，不属于本轮交付物，也未修改任何原始审计文件。

## 3. 技术结论

1. **不能把 27 条 YES 自动等同于最终 B1 必须执行清单。** 逐条审议后建议：
   - `PROPOSED_MUST` 21 条：全部为真实 PostgreSQL 测试；T-013 已从 MUST 移出。
   - `PROPOSED_CONDITIONAL` 3 条：T-026、T-251、T-398。
   - `PROPOSED_SPLIT` 3 条：T-013、T-014、T-399；T-013 的混合测试性质是本轮修正重点。
   - 本轮只修正测试性质，不改变 004 映射、452 条 YES/REVIEW/NO 统计或项目状态边界。
2. **8 条 REVIEW 全部形成独立结论：**
   - T-006 从 B1 排除，保留至 P1。
   - T-409、T-416、T-417、T-418 必须拆分；P3 调拨函数和 `stock_transfers` 断言不得提前进入 B1。
   - T-414、T-415 从 B1 排除；缺少 P3 函数对象时 EXECUTE 权限测试无法独立执行。
   - T-451 继续作为 AUDIT-01 方案 A 待审议候选，不自动升 YES，不改变 AUDIT-01 批准状态。
3. **T-452 继续作为 AUDIT-01 方案 B 未批准条件测试，不得进入当前 B1 必须范围。**
4. **共享机制不等于逐表直接覆盖。** 004 中 T-001、T-003、T-004、T-005、T-009、T-010、T-011、T-012、T-013 等 SHARED/STATIC 证据不得升级为 9 表 DIRECT。
5. **第一批 9 表均需补直接测试建议。** 六张表完全没有 DIRECT；三张已有 DIRECT 的表仍缺复合外键、唯一键、部分唯一索引或项目级 RLS 直接证据。
6. **新增阻断项：** `project_teams.role_id` 在数据字典字段清单中缺失，但在复合外键清单和范围矩阵中要求存在；项目角色撤销依赖 role_id 语义，影响 T-026 类撤权测试的可执行定义。此项为本轮新发现，不回写 004 基线。
7. **本轮不授权 B1。** 所有 `PROPOSED_MUST` 均以实施授权、Design Gate 解除 HOLD 和负责人签署为前提。
8. **T-013 必须按测试性质拆分审议：** 原断言同时包含“DDL 静态核验”与“空库建表成功”。`T-013-STATIC` 为静态 DDL/文档核验，不连接 PostgreSQL、不得宣称空库建表成功；`T-013-PG` 为真实 PostgreSQL 16 空库建表验证，必须等待 B1 与数据库实施授权，本轮禁止创建测试库、执行 DDL 或连接真实数据库。两者只是内部子项标识，不是新增正式测试编号，也不计入 27 条或 452 条统计；正式编号及原始计划待负责人后续审议。

## 4. 阻断项与决策依赖

| 编号 | 阻断项或依赖 | 影响 | 处置建议 |
|---|---|---|---|
| B-01 | Design Gate / G0 HOLD；GD-06 DEFER；GD-07 HOLD；B1/B2/B3 NOT AUTHORIZED | 所有真实 PG 测试不得启动 | 保持状态，等待负责人独立审议 |
| B-02 | SCOPE-OPEN-05 首批 9 表冻结待签署 | 影响 T-014 B1 子断言和逐表补测范围 | 先签署范围，再确认测试编号 |
| B-03 | SCOPE-OPEN-01 `user_roles.supplier_id` 决策待签署 | 影响五列 NULLS NOT DISTINCT 唯一键直接测试 | 签署后再设计该直接测试 |
| B-04 | SCOPE-OPEN-02 `companies` RLS 决策待签署 | 影响租户根自读与 cp_app 无写权直接测试 | 签署后再设计该直接测试 |
| B-05 | `project_teams.role_id` 文档不一致 | 影响 T-026 撤权触发测试 | 设计门禁前统一字段清单、复合 FK 与迁移规格 |
| B-06 | PD-15 与调拨域未签署 | 阻止 P3 调拨函数和 `stock_transfers` 实施 | T-409、T-414~T-418 的 P3 部分保持 P3 |
| B-07 | AUDIT-01 方案 A 待审议、方案 B 未批准 | T-451 待审议，T-452 排除 | 由负责人单独作出范围决定 |
| B-08 | T-251/T-398/T-399 全量静态审计跨阶段 | 可能把 P1/P2/P3 静态项误纳入 B1 | 先拆出首批 9 表子集并确认静态门禁边界 |
| B-09 | T-013 原断言混合静态核验与空库建表成功 | 静态证据与真实 PG 证据不可互相替代 | 接受 T-013 原编号 `PROPOSED_SPLIT`；子项分别列出前置条件与授权；PG 子项未授权不得执行 |

## 5. 本轮产物

| 文件 | 用途 |
|---|---|
| `GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md` | 本总报告 |
| `GD06_B1_27_YES_TESTS_REVIEW_001.md` | 27 条 YES 逐条审议 |
| `GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md` | 8 条 REVIEW 逐条处置 |
| `GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md` | 第一批 9 表直接覆盖缺口 |
| `GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md` | B1 候选范围总矩阵 |
| `GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md` | 负责人审议与签署清单 |
| `tools/gd06_b1_scope_review_validator_v1.py` | 静态一致性校验器 |
| `tools/gd06_b1_scope_review_validator_v1_result.json` | 校验器真实执行结果 |

## 6. 静态校验边界

- 静态校验只证明文件、编号、分类、状态和边界声明的一致性。
- 静态校验 PASS 不代表真实 PostgreSQL 测试通过。
- 静态校验 PASS 不代表 Design Gate PASS。
- 静态校验 PASS 不代表 B1 已授权、已执行或已冻结。
- T-013-PG 本轮没有真实 PASS 证据；任何建表输出、错误、退出码与结构证据只能在独立授权后采集。
- 任何真实数据库行为仍须在独立授权后执行，并保存真实测试证据。

## 7. 必须保持的项目状态

GD-06 DEFER；GD-07 HOLD；Design Gate / G0 HOLD；B1/B2/B3 NOT AUTHORIZED；ORM/Alembic NOT AUTHORIZED；数据库 DDL/DML NOT AUTHORIZED；业务数据库表 0 张；业务 ORM 0；Alembic 业务迁移 0；452 条测试全部 NOT TESTED；项目负责人签署待定。本轮建议不能自动改变以上任何状态。

## 8. 完成报告与自检结果

- 静态校验器：`docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py`
- 实际执行命令：`python docs/audit/20261212/tools/gd06_b1_scope_review_validator_v1.py`
- Python 版本：`3.12.7 (tags/v3.12.7:0b05ead, Oct  1 2024, 03:06:41) [MSC v.1941 64 bit (AMD64)]`
- Python 可执行文件：`D:\Program Files\Python\Python312\python.exe`
- 执行环境：`Windows-11-10.0.26300-SP0 Windows (nt)`；工作目录 `D:\construction`。
- FIX-002 校验执行时间：`2026-12-12T17:36:05+08:00`（取自 FIX-002 结果 JSON 的历史记录，非本轮手工编造）。
- FIX-002 已核验结果：原有 A1–G5 校验保留，新增 H1–H15 对 T-013 测试性质、授权前置、统计一致性和状态边界的语义校验，合计 57 项。
- FIX-002 实际结果：退出码 `0`；PASS=57；FAIL=0；失败详情为空。该结果以 `tools/gd06_b1_scope_review_validator_v1_result.json` 的 FIX-002 历史记录为准。
- FIX-003 当前执行结果：退出码 `0`；PASS=58；FAIL=0；执行时间 `2026-12-12T17:47:37+08:00`。该结果保留为 FIX-003 时间点记录，不覆盖 FIX-002 历史 57 项结果。
- 本次 FIX-004 在 H1–H15 基础上强化 H16，最终覆盖 H1–H16 并保持 A1–G5 完整，建立最终结果磁盘后置核验闭环，合计 58 项；实际结果以同一结果 JSON 的最新记录为准。
- 本次 FIX-004 执行时间：`2026-12-12T17:56:03+08:00`。
- 本次 FIX-004 实际结果：退出码 `0`；PASS=58；FAIL=0；失败详情为空。
- 历史审计文件自检：本轮仅修改本总报告、校验器及其结果 JSON；未覆盖或修改 20261207 原始映射文件与 452 条测试计划。
- Git diff 自检：仅文档与静态校验器变更；无业务代码、无数据库实施、无 ORM、无 Alembic 迁移。
- 推送状态：本轮完成后提交并推送至 GitHub `main`；推送完成后停止，不继续创建数据库对象或启动 B1 测试。

## 9. 执行基线追溯（FIX-003 校正）

- `scope_review_baseline`：`8c0cedfa32e5646784c03399a41467a3659113d1`，为最初候选范围审议基线，历史值继续保留。
- `fix_task`：`GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-002`。
- `fix_task_base`：`52f604639163606cfd279099bd40511ee4a49f26`，为 FIX-002 修改前执行基线。
- FIX-002 完成提交：`2950283671cbc768af4e6c3355e28dd3ba37c38f`，即本轮开始时的远程 `main` HEAD。
- `previous_baseline`：`eee59a313d9349b961f30689f963fd741aa58535`，为更早一轮审议基线。
- 以上基线含义不同，不得相互覆盖；结果 JSON 分别记录历史审议基线、FIX-002 执行前基线及本次实际执行时间/结果。
