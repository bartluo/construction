# GD06 B1 27 条 YES 候选逐条审议记录 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001；修正任务：GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-001
> 上一轮审议基线：远程 `main` HEAD `eee59a313d9349b961f30689f963fd741aa58535`
> 本轮修正基线：远程 `main` HEAD `8c0cedfa32e5646784c03399a41467a3659113d1`
> 004 映射源：`docs/audit/20261207/tools/gd06_tests_mapped_004.json`  
> 本文件仅提出技术建议，不授权 B1、不冻结最终测试子集、不代表任何测试已执行。

## 0. 审议口径

- 004 JSON 重算结果：452 条；B1 `YES=27`、`REVIEW=8`、`NO=417`；27 条 YES 中真实 PostgreSQL 测试 23 条、静态检查 4 条。
- T-013 原编号在本轮改列 `PROPOSED_SPLIT`；`T-013-STATIC` 与 `T-013-PG` 仅为内部审议子项标识，不是新增正式测试编号，不进入 27 条、452 条或上述分类数量统计。
- 审议状态取值仅允许：`PROPOSED_MUST`、`PROPOSED_CONDITIONAL`、`PROPOSED_REMOVE`、`PROPOSED_SPLIT`、`PROPOSED_REVIEW`。
- `SHARED_SECURITY_MECHANISM` 与 `STATIC_DDL/文档核对` 不自动升级为 `DIRECT_TABLE_COVERAGE`。
- 任何 `PROPOSED_MUST` 均只是候选范围建议；执行仍须等待 Design Gate、B1 实施授权和项目负责人签署。
- 本轮发现的新问题只记录，不回写 004 JSON、矩阵、复核日志或完成报告。

## 1. 27 条 YES 逐条审议表

| 测试编号 | 004 原始标记 | 审议状态 | 测试方式 | 原始断言摘要 | 第一批 9 表关系 | P1/P2/P3 依赖 | B1 阶段判断 | 真实 PostgreSQL | 静态检查 | 重复/合并/拆分判断 | 已批准安全设计覆盖 | 未决决策 | 证据位置 | 审议理由 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| T-001 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 租户 A 无法 SELECT/INSERT/UPDATE/DELETE 租户 B 数据 | 9 表 SHARED，不是 DIRECT | 无 | B1 共享租户隔离机制 | YES | NO | 与 T-009/T-010 部分重叠但断言面不同，不合并 | 租户隔离、RLS；04 §4.3 | 无；仍需 B1 实施授权 | JSON T-001；004 矩阵 L38；计划 §1.1；04 §4.3 L67-L75 | 断言清晰可执行，属于首批 RLS 基线安全机制；004 明确 SHARED=9、DIRECT=0，不得记为逐表直接覆盖。 |
| T-003 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 事务级 set_config 互不污染 | 无 DIRECT/SHARED/REFERENCE 表，属 B1-02 上下文机制 | 无 | B1 上下文真实性 | YES | NO | 与 T-411/T-413 覆盖不同失效面，不合并 | 事务上下文真实性、RLS；修订报告 R16-I01 | 无；仍需 B1-02 对象实施授权 | JSON T-003；004 矩阵 L40；计划 §1.1；04 §5.3 L740-L746 | 断言明确，验证事务级上下文隔离；不是任何一表的 DIRECT 覆盖。 |
| T-004 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 归还连接后无残留上下文 | 无 DIRECT/SHARED/REFERENCE 表，属 B1-02 连接池机制 | 无 | B1 上下文污染防护 | YES | NO | 与 T-413 分别覆盖普通归还与 xact_id 不匹配，不合并 | 连接池复用与污染、上下文 token | 无；仍需 B1-02 对象实施授权 | JSON T-004；004 矩阵 L41；计划 §1.1；修订报告 R16-I01 | 断言可执行且属于 B1 共享安全机制；不得升级为 9 表 DIRECT。 |
| T-005 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 插入跨租户引用被数据库拒绝 | 9 表 SHARED，不是 DIRECT | 无 | B1 复合外键防跨租户机制 | YES | NO | 与 T-013 静态目标键核验互补，不合并 | 复合外键、租户隔离；04 §6.1/§6.5 | 无；仍需 B1 实施授权 | JSON T-005；004 矩阵 L42；计划 §1.1；04 §6.1 L1028-L1032 | 数据库层跨租户引用拒绝是已批准设计不变量；004 归类为跨表 SHARED，不能替代逐表直接测试。 |
| T-009 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 单策略 tenant AND project 生效，双 PERMISSIVE 对照验证 OR 失效被排除 | 9 表 SHARED，不是 DIRECT | 无 | B1 RLS 策略组合 | YES | NO | 与 T-001 的跨租户 CRUD 不同，保留独立对照 | RLS、租户隔离、项目隔离；04 §5.2.0 | 无；仍需 B1 实施授权 | JSON T-009；004 矩阵 L46；计划 §1.1；04 §5.2.0 L626-L648 | 直接验证已批准的单策略组合语义；SHARED 口径正确。 |
| T-010 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 缺 tenant_id、缺 project_scope、空 project_scope 均 0 行或写入被拒 | 9 表 SHARED，不是 DIRECT | 无 | B1 fail-closed | YES | NO | 与 T-405/T-406 的 token 真实性测试互补，不合并 | fail-closed、RLS；04 §5.2.3 | 无；仍需 B1 实施授权 | JSON T-010；004 矩阵 L47；计划 §1.1；04 §5.2.3 L711-L725 | 断言清晰且覆盖失败关闭；仍为共享机制测试，不能计入逐表 DIRECT。 |
| T-011 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | WITH CHECK + 触发器双防线 | 9 表 SHARED，不是 DIRECT | 无 | B1 上下文列防改写 | YES | NO | 与 T-025/T-026 的特定表触发器不同，不合并 | 触发器/数据库不变量、RLS；04 §5.4 | 无；仍需 B1 实施授权 | JSON T-011；004 矩阵 L48；计划 §1.1；04 §5.4 L736-L738 | 验证 UPDATE 改 tenant_id/project_id 被拒的双防线，属于 B1 共享不变量。 |
| T-012 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | cp_app 无 BYPASSRLS 且 FORCE RLS 生效 | 9 表 SHARED，不是 DIRECT | 无 | B1 数据库角色边界 | YES | NO | 与审计角色 T-451 范围不同，不合并 | PostgreSQL 角色属性、FORCE RLS；04 §5.1 | 无；仍需 B1 实施授权 | JSON T-012；004 矩阵 L49；计划 §1.1；04 §5.1、§5.2 | 断言清晰可执行，属于 B1 角色属性基线；不是逐表 DIRECT。 |
| T-013 | YES | PROPOSED_SPLIT | 静态检查 + 真实 PostgreSQL 测试（原编号混合两种性质，须拆分） | 每个 FK 的目标唯一键存在（DDL 静态核验 + 空库建表成功） | 9 表 SHARED，不是 DIRECT | 无 | B1 静态核验可先审议；空库建表子项必须等待 B1 与数据库实施授权 | YES（仅 T-013-PG 子项） | YES（仅 T-013-STATIC 子项） | 必须拆分：T-013-STATIC 仅做静态 DDL/文档核验；T-013-PG 为真实 PostgreSQL 16 空库建表验证；两者均不是新增正式编号 | 复合外键、唯一键；04 §6.1/§6.5 | 负责人需先审议是否接受两种测试性质拆分及是否将 T-013-PG 纳入 B1 候选；执行仍需实施授权 | JSON T-013；004 矩阵 L50；P0_B_DESIGN_REVIEW_TEST_PLAN.md §1.2 L29；04 §6.5 L2690-L2705 | 原断言同时包含“DDL 静态核验”和“空库建表成功”，分别属于静态检查与真实 PG 测试；静态子项不得宣称空库建表成功，PG 子项本轮不得执行。004 SHARED 分类正确，不得记为运行时覆盖。 |
| T-014 | YES | PROPOSED_SPLIT | 真实 PostgreSQL 测试 | projects.project_id 恒等于 id；wbs 引用成功 | DIRECT=projects；wbs 为 P1 对象 | 是，wbs_tasks 属 P1 | B1 生成列必须；P1 引用子断言不属于 B1 | YES | NO | 必须拆分：保留 project_id=id 为 B1 DIRECT，删除或移至 P1 的 wbs 引用子断言 | 复合外键、唯一键；05 §3.5 projects | SCOPE-OPEN-05 首批 9 表冻结待签署；P1 未授权 | JSON T-014；004 矩阵 L51；计划 §1.2；05 §3.5 L104-L110 | 004 已说明 B1 可先验证生成列部分；把 P1 子断言留在同一条会形成跨阶段混合，故建议拆分而非原样纳入。 |
| T-025 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 离项后重新入项生成新记录，同一时间仅一条有效任职 | DIRECT=project_teams；REFERENCE=user_roles | 无 | B1 成员历史唯一性 | YES | NO | 与 T-026 的离项撤权不同，不合并 | 部分唯一、触发器；05 §3.6、06 §2 | 无；仍需 B1 实施授权 | JSON T-025；004 矩阵 L62；计划 §1.4；05 §3.6 L112-L118 | 断言清晰，对象属于首批 9 表，直接验证 project_teams 有效任职不变量。 |
| T-026 | YES | PROPOSED_CONDITIONAL | 真实 PostgreSQL 测试 | left_at 置位后项目角色立即失效 | DIRECT=project_teams、user_roles | 无 P1/P2/P3；新增文档一致性前置 | B1 触发撤权 | YES | NO | 与 T-025 互补，不合并 | 触发器、RBAC；06 §2 L32-L39；05 §3.6.1 | 新增阻断：05 §3.6 字段清单缺 role_id，而 04 §6.5、SCOPE、05 §10 要求 role_id 复合 FK | JSON T-026；004 矩阵 L63；04 §6.5 L2698-L2700；05 §3.6 L112-L118；05 §10 L500；06 §2 L32-L39 | 测试目的属于 B1 且对象正确，但项目角色撤销依赖 role_id 语义；在文档不一致解决前只能作条件候选。此项为本轮新增发现，不回写 004。 |
| T-027 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | scope_end 到期后授权检查过滤 | DIRECT=user_roles | 无 | B1 临时授权过期 | YES | NO | 与 T-026 的离项触发撤权不同，不合并 | RBAC、触发器；05 §3.6.1 | SCOPE-OPEN-01 影响 supplier_id 唯一键列但不影响本断言 | JSON T-027；004 矩阵 L64；计划 §1.4；05 §3.6.1 L120-L130 | 断言清晰、对象正确、无 P1/P2/P3 依赖；可列入 B1 直接覆盖建议。 |
| T-251 | YES | PROPOSED_CONDITIONAL | 静态检查 | R13 实际 58 条，静态 DESIGN_PASS 58，真实库未执行 | 9 表 SHARED，不是 DIRECT | 全量 FK 审计跨阶段，非对象执行 | B1 设计审计可用；全量结果不得等同 B1 范围 | NO | YES | 与 T-013/T-398 重叠于目标唯一键核验，建议先拆出首批 9 表子集 | 复合外键；04 §6.5、修订报告 R13 | 需项目负责人确认全量 R13 是否作为 B1 静态门禁 | JSON T-251；004 矩阵 L288；计划 FK 全量审计；04 §6.5 L2755-L2772 | 静态核验可执行，但 58 条覆盖全量 FK；未经范围确认不能把全量结果作为 B1 必须执行结论。 |
| T-398 | YES | PROPOSED_CONDITIONAL | 静态检查 | 数量、列序、目标唯一键与 R13 修正值一致，R15 未新增或删除 FK | 9 表 SHARED，不是 DIRECT | 全量 FK 审计跨阶段 | B1 设计一致性静态检查 | NO | YES | 与 T-251 高度重叠；可合并为同一静态门禁，但不得回写原计划 | 复合外键；R13/R15 一致性 | 需确认 B1 静态门禁边界 | JSON T-398；004 矩阵 L438；计划 Round 15 静态检查；04 §6.5 | 断言可执行且无运行时依赖，但范围是 R13/R15 全量校准；列为条件候选，避免跨阶段静态项被当作 B1 直接覆盖。 |
| T-399 | YES | PROPOSED_SPLIT | 静态检查 | 所有被引用唯一键存在；uq_ste_completed_per_line 为部分唯一索引而非 FK 目标 | 9 表 SHARED；包含 P3 调拨域例外 | 是，uq_ste_completed_per_line 属 P3 调拨域 | B1 目标唯一键子集可留；P3 例外说明不得进入 B1 | NO | YES | 必须拆分：B1 保留被引用唯一键存在性；P3 部分唯一索引例外另列 | 唯一键、复合外键；04 §6.5 | PD-15 未签署，不授权调拨实施 | JSON T-399；004 矩阵 L439；04 §6.5、05 §10；CP_AUDIT_ROLE_ACCESS_DECISION 无关 | 断言混合了 B1 通用唯一键核验与 P3 调拨域例外；虽为静态检查，仍应避免 P3 对象说明进入 B1 必须范围。 |
| T-404 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 返回 token，fn_current_tenant_id=T1、scope={P1}，RLS 允许 P1 行 | 无 DIRECT；B1-02 上下文对象 | 无 P1/P2/P3 业务对象依赖 | B1 上下文真实性 | YES | NO | 与 T-408 分别验证 open 与 role registry，不合并 | RLS、事务上下文；04 §5.3、修订报告 R16-I01 | 无；仍需 B1-02 实施授权 | JSON T-404；004 矩阵 L441；计划 §R16-I01；04 §5.3 L740-L746 | 断言可执行，属于已批准的 B1-02 安全上下文机制；不得据此声称 9 表 DIRECT 覆盖。 |
| T-405 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 无 token 返回 0 行，helpers 返回 NULL，设置 tenant GUC 不授权 | 无 DIRECT；B1-02 | 无 | B1 fail-closed | YES | NO | 与 T-010 的 scope 缺失测试互补，不合并 | 租户隔离、上下文 token；R16-I01 | 无；仍需 B1-02 实施授权 | JSON T-405；004 矩阵 L442；计划 §R16-I01 | 清晰可执行，验证已验证上下文的唯一入口语义。 |
| T-406 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 无 token 时 0 行或写入拒绝，helpers scope 为 NULL | 无 DIRECT；B1-02 | 无 | B1 项目上下文 fail-closed | YES | NO | 与 T-405 分属租户与项目上下文，不合并 | 项目隔离、上下文 token | 无；仍需 B1-02 实施授权 | JSON T-406；004 矩阵 L443；计划 §R16-I01 | 断言可执行，属于 B1 共享安全机制。 |
| T-407 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | tenant 与 scope 同时伪造仍 0 行或拒绝 | 无 DIRECT；B1-02 | 无 | B1 上下文伪造防护 | YES | NO | 与 T-405/T-406 的单项缺失不同，不合并 | 租户隔离、项目隔离、上下文 token | 无；仍需 B1-02 实施授权 | JSON T-407；004 矩阵 L444；计划 §R16-I01 | 断言可执行，验证组合伪造场景；不是逐表覆盖。 |
| T-408 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | fn_is_company_admin=false，跨项目写入被拒，role 只来自 registry | 无 DIRECT；B1-02 角色 registry | 无 | B1 项目隔离与角色来源 | YES | NO | 与 T-404 的 token 打开不同，不合并 | 项目隔离、上下文 token | 无；仍需 B1-02 实施授权 | JSON T-408；004 矩阵 L445；计划 §R16-I01 | 断言覆盖角色来源真实性，属于 B1 上下文安全设计。 |
| T-410 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | TTL 到期后 fn_current_context 为空，RLS 0 行或写入拒绝 | 无 DIRECT；B1-02 TTL | 无 | B1 TTL fail-closed | YES | NO | 与 T-449 的时钟语义对照互补，不合并 | RLS、TTL-01、fail-closed | 无；仍需 B1-02 实施授权 | JSON T-410；004 矩阵 L447；修订报告 R16-9.1 L2069-L2085 | 断言可执行，验证 TTL-01 修复点；不是逐表 DIRECT。 |
| T-411 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | xact_id 不匹配返回 0 行或拒绝，提交后上下文失效 | 无 DIRECT；B1-02 | 无 | B1 事务绑定 | YES | NO | 与 T-413 的连接池复用不同，不合并 | 事务上下文真实性、上下文 token | 无；仍需 B1-02 实施授权 | JSON T-411；004 矩阵 L448；修订报告 R16-I01 | 断言清晰，验证提交后失效语义。 |
| T-412 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | registry 行回滚删除后 0 行或拒绝 | 无 DIRECT；B1-02 | 无 | B1 回滚失效 | YES | NO | 与 T-411 的提交失效互补，不合并 | 事务上下文真实性、触发器 | 无；仍需 B1-02 实施授权 | JSON T-412；004 矩阵 L449；修订报告 R16-I01 | 断言可执行，覆盖回滚路径失败关闭。 |
| T-413 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | 连接池会话复用后 xact_id 不同且 RESET ALL，0 行不继承上下文 | 无 DIRECT；B1-02 连接池 | 无 | B1 连接池隔离 | YES | NO | 与 T-004 的一般残留检查不同，不合并 | 租户隔离、连接池复用与污染 | 无；仍需 B1-02 实施授权 | JSON T-413；004 矩阵 L450；修订报告 R16-I01 | 断言清晰，验证跨会话污染防护。 |
| T-449 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | now 仍为事务开始时间，statement_timestamp 已推进，token 判定过期 | 无 DIRECT；B1-02 TTL | 无 | B1 TTL 语义修复验证 | YES | NO | 与 T-410 的行为验证互补，不合并 | 上下文 token、TTL-01 | 无；仍需 B1-02 实施授权 | JSON T-449；004 矩阵 L486；修订报告 R16-9.1 L2069-L2085 | 断言明确，验证 TTL-01 使用语句时钟的设计修复。 |
| T-450 | YES | PROPOSED_MUST | 真实 PostgreSQL 测试 | clock_timestamp 为 VOLATILE，statement_timestamp 语句内稳定 | 无 DIRECT；B1-02 时钟语义 | 无 | B1 TTL 设计对照 | YES | NO | 与 T-449 不合并，前者为语义对照 | 上下文 token、TTL-01 | 无；仍需 B1-02 实施授权 | JSON T-450；004 矩阵 L487；修订报告 R16-9.1 L2069-L2085 | 断言可执行，支持 TTL 设计正确性；不产生逐表覆盖。 |

## 2. 汇总

- `PROPOSED_MUST`：21 条（全部为真实 PostgreSQL 测试：T-001、T-003、T-004、T-005、T-009、T-010、T-011、T-012、T-025、T-027、T-404、T-405、T-406、T-407、T-408、T-410、T-411、T-412、T-413、T-449、T-450；T-013 已从 MUST 移出）。
- `PROPOSED_CONDITIONAL`：3 条（T-026、T-251、T-398）。
- `PROPOSED_SPLIT`：3 条（T-013、T-014、T-399；T-013 为静态核验与真实 PG 建表的测试性质拆分，T-014 为跨阶段拆分，T-399 为静态范围拆分）。
- `PROPOSED_REMOVE`：0 条。
- `PROPOSED_REVIEW`：0 条。
- 27 条全部保持 004 原始 `YES` 标记不变；本表只改变本轮建议状态。
- `T-013-STATIC` 与 `T-013-PG` 仅为 T-013 原编号的内部审议子项标识，不计入 27 条、452 条或上述分类数量；正式测试编号和原始计划仍待负责人后续审议，不得据此新增或修改正式编号。
