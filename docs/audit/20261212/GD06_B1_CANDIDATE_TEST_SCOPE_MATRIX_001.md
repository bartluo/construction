# GD06 B1 候选测试范围总矩阵 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001；修正任务：GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-001
> 输入范围：004 JSON 的 27 条 YES、8 条 REVIEW，以及必须单独说明边界的 T-452。  
> 本矩阵是技术建议，不是实施授权，不是测试执行结果，不冻结最终 B1 子集。

## 0. 范围类别定义

- `B1 必须执行（真实 PostgreSQL）`：建议进入 B1 必须执行的技术范围，仍须等待实施授权。
- `B1 必须执行（静态检查）`：建议进入 B1 静态门禁，不产生运行时 DIRECT 覆盖。
- `条件候选`：满足明确前置条件后才可执行或确认。
- `拆分测试`：原编号混合跨阶段断言，必须拆分后分别审议。
- `负责人审议`：需项目负责人作出范围或状态决定，技术侧不自动升级。
- `排除项`：不进入当前 B1 范围；可在后续阶段或条件设计中另行审议。

## 1. B1 候选总矩阵

| 测试编号 | 004 标记 | 审议状态 | 范围类别 | 测试目的 | 数据库对象 | 阶段 | 真实 PostgreSQL | 前置条件 | 未决决策 | 预期证据 | 结论理由 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| T-001 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 跨租户 CRUD 隔离 | 9 表 SHARED RLS | B1 | YES | B1-01/B1-02 实施授权 | 无 | 跨租户 SELECT/INSERT/UPDATE/DELETE 均 0 行或拒绝 | 已批准租户隔离机制；SHARED 不计 DIRECT |
| T-003 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 事务级上下文互不污染 | B1-02 上下文 | B1 | YES | B1-02 实施授权 | 无 | set_config 作用域隔离，事务切换后上下文不继承 | 属于 B1 上下文真实性 |
| T-004 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 连接池归还后无残留上下文 | B1-02 连接池机制 | B1 | YES | B1-02 实施授权 | 无 | 归还连接后 helper 为空，RLS 0 行 | 属于 B1 共享污染防护 |
| T-005 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 跨租户引用被数据库拒绝 | 首批 9 表 SHARED 复合 FK | B1 | YES | B1-01 实施授权 | 无 | 跨租户 INSERT 被 FK 拒绝 | 已批准复合外键不变量；仅 SHARED |
| T-009 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | RLS 策略 AND 语义与双 PERMISSIVE 对照 | 9 表 SHARED RLS | B1 | YES | B1-01/B1-02 实施授权 | 无 | 单策略 P1 可见，对照双策略 OR 失效被排除 | 验证已批准策略组合语义 |
| T-010 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 缺失或空上下文 fail-closed | 9 表 SHARED RLS | B1 | YES | B1-01/B1-02 实施授权 | 无 | 缺 tenant_id、缺 scope、空 scope 均 0 行或拒绝 | 属于 B1 失败关闭基线 |
| T-011 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | WITH CHECK 加触发器双防线 | 9 表 SHARED | B1 | YES | B1-01/B1-02 实施授权 | 无 | 修改 tenant_id 或 project_id 被拒 | 共享数据库不变量 |
| T-012 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | cp_app 无 BYPASSRLS，FORCE RLS 生效 | 数据库角色属性 | B1 | YES | B1-02 角色与表实施授权 | 无 | 负向 DML 与角色属性证据 | B1 角色属性边界 |
| T-013 | YES | PROPOSED_SPLIT | 拆分测试 | 原断言同时要求 FK 目标唯一键 DDL 静态核验与空库建表成功，须分为静态子项与真实 PG 子项 | 首批 9 表 SHARED | B1 静态核验；B1 真实 PG 子项待授权 | YES（仅 T-013-PG 子项） | 拆分；T-013-STATIC 需静态门禁授权；T-013-PG 需 B1 与数据库实施授权、PG16 隔离空库 | 负责人需审议是否接受拆分及是否将 PG 子项纳入 B1 候选 | 静态：DDL/设计文档一致性报告；PG：版本、命令、输出、错误、退出码、结构证据（本轮无 PG 证据） | 原编号不再列为静态 MUST；子项不是新增正式编号 |
| T-014 | YES | PROPOSED_SPLIT | 拆分测试 | projects.project_id 生成列恒等；P1 WBS 引用 | projects DIRECT；wbs_tasks 为 P1 | B1 加 P1 | YES（拆分后 B1 部分） | 拆分；SCOPE-OPEN-05 签署；P1 不在 B1 | SCOPE-OPEN-05 | 生成列真实 PG 断言；P1 断言另列 | 原编号不得原样进入 B1 |
| T-025 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 同一时间仅一条有效任职 | project_teams | B1 | YES | B1-01 实施授权 | 无 | 有效任职唯一性冲突与重新入项新记录 | 首批表 DIRECT 建议 |
| T-026 | YES | PROPOSED_CONDITIONAL | 条件候选 | 离项后项目角色立即失效 | project_teams、user_roles | B1 | YES | 解决 project_teams.role_id 文档不一致 | role_id 复合 FK 文档冲突 | 触发器撤权真实 PG 证据 | 目的属于 B1，但文档阻断未解决 |
| T-027 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | scope_end 到期后授权过滤 | user_roles | B1 | YES | B1-01 实施授权 | SCOPE-OPEN-01 不影响本断言 | 到期后检查拒绝证据 | 首批表 DIRECT 建议 |
| T-251 | YES | PROPOSED_CONDITIONAL | 条件候选 | R13 全量 58 FK 静态审计 | 全量 FK，含首批 9 表子集 | B1 静态审计 | NO | 确认 B1 静态门禁边界并拆出首批子集 | 范围决策待确认 | 首批子集一致性与全量静态报告 | 全量结果不得等同 B1 必须范围 |
| T-398 | YES | PROPOSED_CONDITIONAL | 条件候选 | FK 数量列序与 R13 修正一致 | 全量 FK，含首批 9 表子集 | B1 静态审计 | NO | 确认 R13/R15 静态门禁边界 | 范围决策待确认 | 静态一致性报告 | 与 T-251 重叠，需先确认边界 |
| T-399 | YES | PROPOSED_SPLIT | 拆分测试 | 被引用唯一键存在及 P3 部分唯一索引例外 | 首批目标唯一键与 P3 uq_ste_completed_per_line | B1 静态子集；P3 例外 | NO | 拆分后 B1 子集可执行 | PD-15 未签署 | B1 唯一键静态证据 | P3 例外说明不得进入 B1 必须范围 |
| T-404 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | token 打开与 RLS 允许合法项目行 | B1-02 上下文对象 | B1 | YES | B1-02 实施授权 | 无 | token、helpers、RLS 行证据 | B1 共享安全机制，非 DIRECT |
| T-405 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 无 token fail-closed | B1-02 上下文对象 | B1 | YES | B1-02 实施授权 | 无 | 0 行、helpers NULL、GUC 伪造无效证据 | B1 共享安全机制，非 DIRECT |
| T-406 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 无项目 scope 写入拒绝 | B1-02 上下文对象 | B1 | YES | B1-02 实施授权 | 无 | 0 行或写入拒绝证据 | B1 共享安全机制，非 DIRECT |
| T-407 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | tenant 与 scope 同时伪造仍拒绝 | B1-02 上下文对象 | B1 | YES | B1-02 实施授权 | 无 | 伪造上下文无效证据 | B1 共享安全机制，非 DIRECT |
| T-408 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 管理员判定与项目角色来源真实性 | B1-02 上下文与 role registry | B1 | YES | B1-02 实施授权 | 无 | fn_is_company_admin 与跨项目写入拒绝证据 | B1 共享安全机制，非 DIRECT |
| T-410 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | TTL 到期 fail-closed | B1-02 TTL 上下文 | B1 | YES | B1-02 实施授权 | 无 | statement_timestamp 过期证据 | B1 共享安全机制，非 DIRECT |
| T-411 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | xact_id 不匹配与提交后失效 | B1-02 上下文 registry | B1 | YES | B1-02 实施授权 | 无 | 提交后 0 行或拒绝证据 | B1 共享安全机制，非 DIRECT |
| T-412 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 回滚后 registry 删除并失效 | B1-02 上下文 registry | B1 | YES | B1-02 实施授权 | 无 | 回滚后 0 行或拒绝证据 | B1 共享安全机制，非 DIRECT |
| T-413 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | 连接池会话复用不继承上下文 | B1-02 连接池与 registry | B1 | YES | B1-02 实施授权 | 无 | RESET ALL 与 xact_id 不同证据 | B1 共享安全机制，非 DIRECT |
| T-449 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | now 与 statement_timestamp 语义对照 | B1-02 TTL 时钟语义 | B1 | YES | B1-02 实施授权 | 无 | TTL 修复点证据 | B1 共享安全机制，非 DIRECT |
| T-450 | YES | PROPOSED_MUST | B1 必须执行（真实 PostgreSQL） | clock_timestamp 波动性与 statement_timestamp 稳定性 | B1-02 TTL 时钟语义 | B1 | YES | B1-02 实施授权 | 无 | 时钟函数语义证据 | B1 共享安全机制，非 DIRECT |
| T-006 | REVIEW | PROPOSED_REMOVE | 排除项 | 跨项目 WBS/任务引用拒绝 | P1 WBS/任务表；projects 仅 REFERENCE | P1 | YES（仅 P1） | P1 授权与实施 | 无 | P1 阶段真实 PG 证据 | P1 对象不能当作首批 9 表 DIRECT |
| T-409 | REVIEW | PROPOSED_SPLIT | 拆分测试 | 无 token 调用 P3 函数返回 TRUE 哨兵 | B1 上下文 fail-closed 与 P3 调拨函数 | B1 子集；P3 主体 | YES（P3 部分） | 拆分；P3 函数与调拨表授权 | PD-15 未签署 | B1 子集由 T-405/T-406 覆盖；P3 另证 | 原编号不得原样进入 B1 |
| T-414 | REVIEW | PROPOSED_REMOVE | 排除项 | 三类非授权角色无 EXECUTE | P3 调拨函数 | P3 | YES（仅 P3） | P3 函数创建与授权批准 | PD-15 未签署 | P3 阶段 42501 证据 | 缺少 P3 函数对象时 B1 无法独立执行 |
| T-415 | REVIEW | PROPOSED_REMOVE | 排除项 | PUBLIC 与无授权角色无 EXECUTE | P3 调拨函数 | P3 | YES（仅 P3） | P3 函数创建与 REVOKE PUBLIC 批准 | PD-15 未签署 | P3 阶段 42501 证据 | 静态矩阵不能替代 B1 真实执行 |
| T-416 | REVIEW | PROPOSED_SPLIT | 拆分测试 | 有效成员返回真实 EXISTS | B1 上下文 scope 与 P3 调拨函数 | B1 子集；P3 主体 | YES（P3 部分） | 拆分；P3 数据准备授权 | PD-15 未签署 | B1 子集由 T-404/T-408 覆盖；EXISTS 留 P3 | 跨阶段断言混合 |
| T-417 | REVIEW | PROPOSED_SPLIT | 拆分测试 | 仅 P1 scope 无法探测 P3/P4 且删除被拒 | B1 scope 与 P3 stock_transfers | B1 子集；P3 主体 | YES（P3 部分） | 拆分；P3 对象授权 | PD-15 未签署 | B1 scope 证据；P3 DELETE 与哨兵证据另列 | 不得提前验证调拨对象 |
| T-418 | REVIEW | PROPOSED_SPLIT | 拆分测试 | 直接调用与 policy 使用同一上下文且删除被拒 | B1 上下文来源与 P3 调拨对象 | B1 子集；P3 主体 | YES（P3 部分） | 拆分；P3 对象授权 | PD-15 未签署 | B1 上下文一致性证据；P3 调拨一致性另列 | P3 函数与表断言不得并入 B1 |
| T-451 | REVIEW | PROPOSED_REVIEW | 负责人审议 | AUDIT-01 方案 A 审计只读边界 | cp_audit_ro 与首批 RLS 表 | B1 候选 | YES | AUDIT-01 范围签署；B1-01/B1-02 授权；cp_audit_ro 如获准创建 | AUDIT-01 方案 A 待审议 | A/B/C/D/E 子场景证据 | 保持待审议候选，不自动升 YES |
| T-452 | NO | PROPOSED_REMOVE | 排除项 | AUDIT-01 方案 B 跨租户审计导出 | cp_audit_ro-export 独立凭据 | 条件测试 | YES（未批准条件测试） | 方案 B 获正式批准并完成独立部署审批 | AUDIT-01 方案 B 未批准 | 未来条件设计证据 | 不得进入当前 B1 必须范围 |

## 1.1 T-013 内部子项审议（不计入 452 正式编号）

> T-013-STATIC 与 T-013-PG 仅为本轮候选范围审议的内部子项标识，不是新增正式测试编号，不进入上方 36 条主表、27 条 YES 或 452 条统计。正式测试编号和原始计划仍待负责人后续审议。

| 子项标识 | 关联原编号 | 测试性质 | 004 编号关系 | need_pg | 前置条件 | 预期证据 | 授权要求 | 范围结论 |
|---|---|---|---|---|---|---|---|---|
| T-013-STATIC | T-013 | 静态检查 | 非新增正式测试编号；不计入 452，也不计入 27 条原编号统计 | NO | B1 静态门禁授权；设计文档与获准建表 DDL 可用 | DDL 静态核验报告；源字段存在、目标字段存在、目标唯一键存在、复合唯一键列序匹配、NULLS NOT DISTINCT 语义及设计文档一致性记录；不得提供真实 PG PASS 证据 | 不需要真实 PostgreSQL 执行；不得宣称空库建表成功 | 静态检查候选，待负责人审议 |
| T-013-PG | T-013 | 真实 PostgreSQL 测试 | 非新增正式测试编号；不计入 452，也不计入 27 条原编号统计 | YES | B1 与数据库实施授权；PostgreSQL 16；独立、空白、隔离的测试数据库 | PostgreSQL 版本、建表命令、执行输出、错误信息、退出码、数据库结构证据；首批 9 表依赖顺序、FK 目标唯一键解析与复合 FK 列序正确性的真实证据 | 必须等待 B1 和数据库实施授权；本轮禁止创建测试数据库、执行 DDL 或连接真实数据库 | 真实 PG 候选，未授权不得执行 |

## 2. 数量汇总

- 主表候选记录 36 条：27 条 YES、8 条 REVIEW、1 条必须说明边界的 NO（T-452）；T-013 原编号已改列 `PROPOSED_SPLIT`。
- 27 条 YES 原编号分类：PROPOSED_MUST=21、PROPOSED_CONDITIONAL=3、PROPOSED_SPLIT=3（T-013、T-014、T-399）。
- 建议列为 B1 必须执行：真实 PostgreSQL 21 条；静态检查不再以 T-013 原编号列入 MUST，仅 T-013-STATIC 作为内部静态子项候选。
- 条件候选：3 条（T-026、T-251、T-398）。
- 拆分测试：7 条（36 条主矩阵口径；T-013、T-014、T-399、T-409、T-416、T-417、T-418；T-013 为静态核验与真实 PG 建表的测试性质拆分，T-014 为跨阶段拆分，T-399 为静态范围拆分，T-409、T-416、T-417、T-418 为跨阶段拆分）。
- 统计口径区分：上述 7 条是 36 条主矩阵中 `PROPOSED_SPLIT` 的数量，包含 3 条 YES（T-013、T-014、T-399）与 4 条 REVIEW（T-409、T-416、T-417、T-418）；不得与“27 条 YES 原编号分类”的 `PROPOSED_SPLIT=3` 混用。
- T-013 内部子项：T-013-STATIC（静态检查候选）与 T-013-PG（真实 PG 候选）均不是新增正式编号，不进入 36 条主表、27 条或 452 条统计；静态子项不得提供真实 PG PASS 证据，PG 子项必须等待授权。
- 排除项：4 条（T-006、T-414、T-415、T-452）。
- 负责人审议：1 条（T-451）。
- 上述分类不包含 417 条 NO 的自动纳入；除 T-452 边界说明外，其余 NO 不在本候选矩阵内。
