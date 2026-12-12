# GD06 B1 8 条 REVIEW 测试逐条处置建议 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001  
> 审议对象：004 JSON 中 `b1_candidate=REVIEW` 的全部 8 条测试  
> 004 JSON 重算清单：T-006、T-409、T-414、T-415、T-416、T-417、T-418、T-451  
> 本文件只提出技术处置建议，不改变 004 原始标记，不授权 B1，不冻结测试子集。

## 0. 处置口径

- `PROPOSED_REMOVE`：从当前 B1 候选范围移除，保留在后续阶段或条件设计中另行审议。
- `PROPOSED_SPLIT`：原测试混合 B1 与 P1/P2/P3 断言，必须拆分后分别审议；原编号不得原样进入 B1。
- `PROPOSED_REVIEW`：证据不足或依赖负责人决策，继续待审议，不得自动升为 YES。
- 对 P3 调拨函数和 `stock_transfers` 的任何验证不得提前进入 B1；静态文档核对也不能被称为运行时覆盖。
- T-451 继续保持 AUDIT-01 方案 A 待审议候选；T-452 是方案 B 未批准条件测试，不在本 8 条内但边界必须同步保持。

## 1. 8 条 REVIEW 逐条处置表

| 测试编号 | 004 原始标记 | 审议状态 | 原始断言 | B1 可独立部分 | 跨阶段或 P3 部分 | 前置条件 | 证据位置 | 独立结论 |
|---|---|---|---|---|---|---|---|---|
| T-006 | REVIEW | PROPOSED_REMOVE | 项目 A 引用项目 B WBS/任务表被拒绝 | 无可独立成立的 B1 子断言；projects 仅为 REFERENCE，不构成直接覆盖 | WBS/任务表属 P1，非第一批 9 表 | P1 WBS/任务表设计、实施和授权完成后在 P1 审议 | 004 JSON T-006；004 矩阵 L43；计划 §1.1 L17；003 完成报告 L162 | 从 B1 候选中排除。不能把 P1 对象测试当作 projects 的 DIRECT 覆盖，也不建议为了统计拆分出一个无实质对象断言的 B1 子测试。 |
| T-409 | REVIEW | PROPOSED_SPLIT | 无 token 调用 fn_transfer_has_completed_execution 返回 TRUE 哨兵 | 可拆出无 token 时 helpers 返回 NULL、RLS 0 行或写入拒绝的 B1 fail-closed 断言；该断言已由 T-405/T-406 覆盖 | 函数 fn_transfer_has_completed_execution 返回值与 P3 `stock_transfers` 调拨域属 P3 | P3 函数与调拨表批准实施后，才可执行该函数的真实返回值测试 | 004 JSON T-409；计划 §R16-I01 L687；修订报告 R15-I02、R16-I01；004 矩阵 L472 | 原编号不得原样进入 B1。B1 上下文真实性可在现有 B1 用例中独立覆盖；P3 函数存在性和返回哨兵验证保留在 P3。 |
| T-414 | REVIEW | PROPOSED_REMOVE | cp_worker、cp_audit_ro、cp_admin 调用 fn_transfer_has_completed_execution 均无 EXECUTE，返回 42501 | 不能独立执行；B1 上下文函数的 EXECUTE 权限可另设新测试，但不是本编号 | 被测对象 fn_transfer_has_completed_execution 属 P3 | P3 函数创建、授权矩阵批准并实施后执行 | 004 JSON T-414；计划 §R16-I01 L692；04 §6.6.4 L1680-L1718；004 矩阵 L477 | 从 B1 排除。EXECUTE 负向测试必须有真实函数对象；不得用 B1 上下文函数替代后仍沿用 T-414 编号。 |
| T-415 | REVIEW | PROPOSED_REMOVE | PUBLIC 或无授权角色调用函数返回 42501 | 不能独立执行；PUBLIC REVOKE 原则可在静态权限矩阵中核对，但不是本编号 | 被测函数属 P3 | P3 函数存在且 REVOKE PUBLIC 授权脚本获批准后执行 | 004 JSON T-415；计划 §R16-I01 L693；04 §6.6.4 L1762-L1776；004 矩阵 L478 | 从 B1 排除。静态核对不能替代真实 PG 的 EXECUTE 负向测试，也不能把 P3 函数权限提前纳入 B1。 |
| T-416 | REVIEW | PROPOSED_SPLIT | 有效 token 的正常成员调用函数返回真实 EXISTS | 可拆出有效 token、scope 与 role registry 来源真实性断言，已由 T-404/T-408 覆盖 | 返回真实 EXISTS 依赖 P3 调拨函数、TR1 及参与方数据 | P3 函数、调拨表和参与方数据获准实施后执行 | 004 JSON T-416；计划 §R16-I01 L694；004 矩阵 L479 | 原编号不得原样进入 B1。拆分后 B1 部分只保留已验证上下文与项目范围真实性，P3 EXISTS 断言留在 P3。 |
| T-417 | REVIEW | PROPOSED_SPLIT | 仅 P1 scope 的 U1 调用 P3 函数返回 TRUE 常量，DELETE TR9 被拒且无法探测 P3/P4 | 可拆出仅 P1 scope 不得访问其他项目范围、伪造 GUC 不改变上下文结果的 B1 断言 | 函数 TRUE 哨兵、DELETE stock_transfers、TR9 与 P3/P4 执行事实均属 P3 | P3 调拨对象和 RLS 策略获准实施后执行 P3 部分 | 004 JSON T-417；计划 §R16-I01 L695；04 §6.6.4 L1318-L1400；004 矩阵 L480 | 原编号不得原样进入 B1。拆分后 B1 部分可用首批表验证项目范围真实性；不得提前验证调拨函数或调拨表删除策略。 |
| T-418 | REVIEW | PROPOSED_SPLIT | 直接调用与 policy 内调用使用同一 fn_current_*，伪造 GUC 不改变结果；TR1 draft 与 EX1 completed 下删除被拒 | 可拆出已验证上下文是 RLS 与 DEFINER 路径唯一来源、伪造身份 GUC 无效的 B1 断言 | TR1、EX1、stock_transfers 删除策略与调拨函数一致性属 P3 | P3 调拨对象获准实施后再验证调拨域一致性 | 004 JSON T-418；计划 §R16-I01 L696；04 §6.6.4 L1318-L1400；004 矩阵 L481 | 原编号不得原样进入 B1。B1 可验证共享上下文真实性，但调用一致性结论涉及 P3 函数和表时必须留在 P3。 |
| T-451 | REVIEW | PROPOSED_REVIEW | 方案 A 下 cp_audit_ro 无 BYPASSRLS；跨租户、跨项目、无上下文均 0 行，写权限 42501，合法项目读取允许 | 设计上 A/B/C/E 属 B1 RLS 与上下文断言，D 属 GRANT 权限边界；可作为 B1 候选子集 | 无 P3 对象依赖；但属于 AUDIT-01 方案 A 的负责人范围审议事项 | AUDIT-01 方案 A 候选状态由负责人正式审议；B1-01/B1-02 实施授权；cp_audit_ro 对象如获准创建；A~E 子场景逐项确认 | 004 JSON T-451；004 矩阵 L488；计划 §HOLD-001 AUDIT-01 L739、L754；CP_AUDIT_ROLE_ACCESS_DECISION §8 L125-L140；修订报告 R16-9.2 L2097-L2108 | 继续保持待审议候选，不自动列为 YES，不改变 AUDIT-01 批准状态。方案 A 的设计存在不等于本轮 B1 范围已批准；不得将 T-451 写成已签署或已通过。 |

## 2. 边界同步事项

- T-452 是 AUDIT-01 方案 B 条件测试，004 标记为 `NO`，方案 B 未批准；不得进入当前 B1 必须执行范围。
- T-409、T-416、T-417、T-418 的 B1 子断言即使可由 T-404/T-405/T-406/T-408 等现有 B1 用例覆盖，也不得反向把原 REVIEW 测试整体升为 YES。
- T-414、T-415 的 EXECUTE 权限测试不能在缺少 P3 函数对象时独立执行；静态权限矩阵只能作为设计证据。
- 8 条 REVIEW 的 004 原始标记保持不变；本表状态仅为本轮技术建议。
