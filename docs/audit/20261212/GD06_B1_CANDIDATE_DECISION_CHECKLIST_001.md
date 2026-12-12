# GD06 B1 候选范围决策清单 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001；修正任务：GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-001
> 用途：供项目负责人独立审议和签署。  
> 边界：下表“技术建议”由审计侧提出；“负责人最终决定”“签署”“日期”均为空白，必须项目负责人填写。技术建议不是签署，不构成批准。

## 0. 当前项目状态（必须保持）

| 项 | 当前状态 | 本轮是否改变 |
|---|---|---|
| GD-06 | DEFER，等待候选范围正式审议 | 否 |
| GD-07 | HOLD | 否 |
| Design Gate / G0 | HOLD | 否 |
| B1/B2/B3 | NOT AUTHORIZED | 否 |
| ORM/Alembic | NOT AUTHORIZED | 否 |
| 数据库 DDL/DML | NOT AUTHORIZED | 否 |
| 业务数据库表 | 0 张 | 否 |
| 业务 ORM | 0 | 否 |
| Alembic 业务迁移 | 0 | 否 |
| 452 条测试 | 全部 NOT TESTED | 否 |
| 项目负责人签署 | 待定 | 否 |

## 1. 技术建议与负责人决定分离表

| 编号 | 事项 | 技术建议 | 证据位置 | 负责人最终决定（待填写） | 签署（待填写） | 日期（待填写） |
|---|---|---|---|---|---|---|
| D-01 | 是否接受本轮候选范围分类口径 | 接受 21 条 PROPOSED_MUST、3 条 PROPOSED_CONDITIONAL、3 条 PROPOSED_SPLIT 的 27 条 YES 审议结果； acceptance 不等于 B1 授权 | GD06_B1_27_YES_TESTS_REVIEW_001.md §2 | 待填写 | 待填写 | 待填写 |
| D-02 | B1 真实 PostgreSQL 必须执行候选 | 建议 21 条：T-001、T-003、T-004、T-005、T-009、T-010、T-011、T-012、T-025、T-027、T-404、T-405、T-406、T-407、T-408、T-410、T-411、T-412、T-413、T-449、T-450；仅在实施授权后执行 | GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md §1 | 待填写 | 待填写 | 待填写 |
| D-03 | B1 静态检查候选 | T-013 原编号已改列 `PROPOSED_SPLIT`，不再作为静态 MUST；建议将 T-013-STATIC 作为内部静态检查子项候选，不把 SHARED 静态结果升级为 DIRECT | GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md §1、§1.1 | 待填写 | 待填写 | 待填写 |
| D-04 | 条件候选 | T-026、T-251、T-398 仅在列明前置条件满足后确认；不得自动升为 MUST | GD06_B1_27_YES_TESTS_REVIEW_001.md §1；GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md §1 | 待填写 | 待填写 | 待填写 |
| D-05 | 跨阶段拆分 | T-013 测试性质拆分见 D-13；T-014 拆出 projects.project_id 生成列 B1 测试与 P1 WBS 引用；T-409、T-416、T-417、T-418 拆出 B1 上下文子断言与 P3 调拨断言；T-399 拆出 B1 目标唯一键子集与 P3 例外说明 | GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md §1 | 待填写 | 待填写 | 待填写 |
| D-06 | 排除项 | T-006、T-414、T-415、T-452 不进入当前 B1 必须范围 | GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md §1；GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md §1 | 待填写 | 待填写 | 待填写 |
| D-07 | T-451 方案 A | 继续保持 AUDIT-01 方案 A 待审议候选；不自动升 YES；不改变 AUDIT-01 批准状态；要求逐项审议 A~E 子场景 | GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md T-451；CP_AUDIT_ROLE_ACCESS_DECISION §8 L125-L140 | 待填写 | 待填写 | 待填写 |
| D-08 | T-452 方案 B | 继续保持方案 B 未批准；只作未来条件测试，不得进入当前 B1 | 004 矩阵 L489；003 完成报告 L174 | 待填写 | 待填写 | 待填写 |
| D-09 | 首批 9 表 DIRECT 补测 | 同意六张 DIRECT=0 表和三张部分 DIRECT 表均需新增逐表直接测试；新增测试另行编号和设计，不修改 452 原计划 | GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md §1、§2 | 待填写 | 待填写 | 待填写 |
| D-10 | project_teams.role_id 文档不一致 | 要求在设计门禁前解决 05 §3.6 字段清单缺 role_id 与 04 §6.5、SCOPE、05 §10 要求 role_id 复合 FK 的不一致 | 04 §6.5 L2698-L2700；05 §3.6 L112-L118；05 §10 L500 | 待填写 | 待填写 | 待填写 |
| D-11 | SCOPE-OPEN-01/02/05 | 首批 9 表冻结、companies RLS、user_roles.supplier_id 决策签署前，相关直接测试不得转为已批准范围 | CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md §3.1/§3.2/GD-04 | 待填写 | 待填写 | 待填写 |
| D-12 | 静态校验边界 | 接受静态校验仅证明文件一致性，不代表 Design Gate PASS，不代表真实 PostgreSQL 测试通过 | GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md §6 | 待填写 | 待填写 | 待填写 |
| D-13 | T-013 拆分审议决定 | 请负责人决定是否接受 T-013 原编号拆为 T-013-STATIC（静态 DDL/文档核验）与 T-013-PG（真实 PostgreSQL 16 隔离空库建表）两种测试性质，以及是否将 T-013-PG 纳入 B1 候选；两者只是内部子项标识，不是新增正式测试编号，不进入 27/452 统计；STATIC 不宣称空库建表成功，PG 子项须在 B1 与数据库实施授权后执行，本轮禁止创建数据库、执行 DDL 或连接真实数据库 | GD06_B1_27_YES_TESTS_REVIEW_001.md T-013；GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md §1、§1.1 | 待填写 | 待填写 | 待填写 |

## 2. 需负责人独立签署的声明

负责人签署即表示已独立审阅本轮八份产物并作出明确决定。签署前必须保持：

1. 本轮产物是候选范围建议，不是 B1 授权，不是测试执行结果。
2. 452 条测试仍全部 NOT TESTED。
3. 业务数据库表、业务 ORM、Alembic 业务迁移数量仍为 0。
4. 未执行 DDL、DML、真实 PostgreSQL 业务测试。
5. 未修改原始 452 条测试计划、004 JSON、004 矩阵、003 复核日志或 003 完成报告。
6. Design Gate / G0、GD-06、GD-07 状态未被本轮产物改变。
7. T-013-STATIC 与 T-013-PG 仅为内部子项标识，不是新增正式测试编号；T-013-PG 未获授权执行，本轮未创建数据库、未执行 DDL、未连接真实数据库。

负责人最终决定栏为空即表示尚未签署；任何技术建议不得被解释为已签署。
