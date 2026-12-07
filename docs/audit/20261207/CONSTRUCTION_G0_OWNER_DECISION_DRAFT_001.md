# Construction G0 负责人决策草案（001）

**任务编号：** CONSTRUCTION-G0-GATE-REMEDIATION-001
**草案日期：** 2026-12-07
**基线：** `9490cdf8da415ffd719c3bafd3de0424c50371b8`
**性质：** **决策草案，不是批准记录**；未签字、未生效、不构成 B1 授权

---

## 技术决定同步状态（2026-12-07）

> 本草案是历史草案，不是当前决策主文件。技术负责人已于 2026-12-07 在唯一主决策文件 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 中对 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`）。本草案原“建议”不再作为待选项，仅保留历史追溯；项目负责人签署仍全部待定，本草案不构成批准、不构成实施授权。

| 事项 | 技术决定状态（2026-12-07） | 项目负责人签署 |
|---|---|---|
| GD-01 阶段流程 | 批准 G0/G1/G2 分离；G0 PASS 不自动授权 | 待签署 |
| GD-02 `user_roles.supplier_id` | 批准 P0 可空列、不建 FK、P3 补 FK | 待签署 |
| GD-03 `companies` RLS | 批准租户根自读 RLS；`cp_app` 无写权 | 待签署 |
| GD-04 第一批 9 表 | 批准冻结 9 张及迁移顺序 | 待签署 |
| GD-05 阶段条件拆分 | 批准 G0/G1/B1/G2 条件拆分 | 待签署 |
| GD-06 B1 测试子集 | **DEFER**：不冻结；先完成 452 条测试映射 | 待签署 |
| GD-07 Design Gate | **维持 HOLD** | 待签署 |
| SCOPE-OPEN-01~05 | 均已作出技术决定；非 CLOSED | 待签署 |
| PD-15 库存表 RLS | 批准项目级 RLS；不纳入第一批 9 表；不授权实施 | 待签署 |

**边界：** 技术决定不等于项目负责人批准，不等于已实施或已验证；Design Gate 仍为 HOLD，B1/B2/B3 仍为 NOT AUTHORIZED，452 条测试仍为 0 执行、452 NOT TESTED。

---

## 0. 使用说明

- 本文件仅供项目负责人审议；所有 `建议` 均未生效。
- 不将任何 SCOPE-OPEN/PD/OI 标记为 CLOSED。
- 不填写负责人签字或批准日期。
- Design Gate 当前保持 `HOLD`，不得在草案中预填 PASS。

---

## GD-01：Gate / B1 流程

**建议：采用 G0 / G1 / G2 三阶段分离。**

| 阶段 | 名称 | 职责 | 前置 | 产出 |
|---|---|---|---|---|
| G0 | Design Gate Review | 审设计完整性、一致性、A 类阻断、B-09a/B-10a/B-11a 静态证据；书面 PASS 或 HOLD | A 类关闭 | Gate 决定记录 |
| G1 | B1 Implementation Authorization | 独立签发 B1 授权：目录、5 角色、9 表、迁移/安全基础设施、测试环境、B1 测试子集、禁止范围、验收标准 | G0 PASS | B1 授权记录 |
| G2 | B1 Implementation Acceptance | 真实 PG16 验证角色/pgcrypto/DEFINER/search_path/REVOKE/RLS/fail-closed/9 表/测试子集 | G1 授权 + B1 实施完成 | 验收报告 |

**待负责人确认：** 是否批准该三阶段流程，并明确“G0 PASS 不自动产生 G1 授权；G1 不自动覆盖 B2/B3”。

---

## GD-02：`user_roles.supplier_id`

**技术建议：P0 保留可空列，不建立 FK；P3 建立 `suppliers` 后再补 FK。**

| 项 | 内容 |
|---|---|
| 当前设计 | `user_roles` 含 `supplier_id` 可空列；唯一键含该列（矩阵 §2） |
| 选择 A：P0 建可空列 | 唯一键保持 `(tenant_id, user_id, role_id, project_id, supplier_id)`，使用 `NULLS NOT DISTINCT`；P0 不建 FK；P3 补 `(tenant_id, supplier_id) → suppliers` |
| 选择 B：P0 不建列 | 唯一键改为 4 列；P3 需新增列、重建唯一键并迁移数据 |
| 影响 | 影响 `user_roles` DDL、唯一约束、P3 迁移复杂度 |
| 推荐 | **选择 A**：避免 P0 为不存在实体建 FK，同时保持 P3 可平滑补列 |
| 不决策后果 | 9 表迁移无法冻结；唯一键列数不确定 |
| 验收 | 负责人书面选择；迁移规格与 05 数据字典一致 |

**此决定不关闭 SCOPE-OPEN-01；需负责人明确批准后才可标记 CLOSED。**

---

## GD-03：`companies` RLS

**技术建议：采用自读策略；`cp_app` 无 INSERT/UPDATE/DELETE 权限。**

| 项 | 内容 |
|---|---|
| 读取边界 | `id = fn_current_tenant_id()` 的租户根行可读；无上下文 0 行；跨租户 0 行 |
| 写入边界 | 公司主数据只允许 `cp_migration`/受控管理员写入；`cp_app` 无写权 |
| 依据 | 租户根是隔离起点；避免 `cp_app` 改写 `companies` 导致租户边界漂移 |
| 不决策后果 | 9 表 RLS 首表未定，B1-04 无法冻结 |
| 验收 | 策略文本 + 真实 PG 跨租户/无上下文测试 |

**此决定不关闭 SCOPE-OPEN-02。**

---

## GD-04：第一批 9 张表冻结

**技术建议：冻结以下 9 张表（顺序即迁移顺序）：**

1. `companies`
2. `users`
3. `roles`
4. `permissions`
5. `role_permissions`
6. `project_groups`
7. `projects`
8. `project_teams`
9. `user_roles`

| 项 | 内容 |
|---|---|
| 依据 | 14 Backlog CORE-04（6 张）+ CORE-06（3 张）；`project_groups` 是 `projects.group_id` 复合 FK 的目标表 |
| 不纳入 | `audit_logs`、`outbox_events`、`business_event_logs`、`document_sequences`、`idempotency_records` 放 B2；P1-P4 表不进入 B1 |
| 变更规则 | 冻结后新增/删除表必须走新决策，不得在迁移中临时增减 |
| 验收 | 负责人批准 9 张清单；范围矩阵版本冻结 |

**此决定不关闭 SCOPE-OPEN-05，需负责人书面冻结后才可标记 CLOSED。**

---

## GD-05：B1 前置条件

**建议按下表拆分；G0 不要求 B1 实施行为已完成。**

| 条件 | G0 审查 | G1 授权前确认 | B1 实施/验收 |
|---|---|---|---|
| B-01 PG16 | 设计依赖 | 测试库版本/扩展可用 | 实际建库验证 |
| B-02a pgcrypto | 设计依赖 | 允许安装、版本、schema | 安装并验证 |
| B-03 密钥来源 | 密钥模型 | 生成/长度/注入/轮换方案 | 注入/轮换演练 |
| B-04 Secret Manager | 要求 | 服务/路径/权限/隔离 | 配置与演练 |
| B-05 TLS | 强制要求 | 传输策略 | 强制并验证 |
| B-06 SQL 参数日志 | 脱敏要求 | 关闭/脱敏策略 | 配置核验 |
| B-07 连接池 | token 绑定要求 | session/transaction 模式 | 验证不串用 |
| B-08a 数据库角色 | 5 角色/NOBYPASSRLS 设计 | 角色清单/成员/权限边界 | 创建并查 `pg_roles` |
| B-09a search_path | 静态审 DDL/全限定 | 批准函数模板 | 创建并查 `proconfig` |
| B-10a REVOKE PUBLIC | 静态审 REVOKE | 批准权限模板 | 执行并查权限矩阵 |
| B-11a 失败关闭 | 审失败关闭矩阵 | 批准测试场景 | 真实 PG 测试 |

**G1 授权前确认清单（固定）：**

- B-01 PG16 测试环境版本；
- B-02a pgcrypto 安装许可、版本和 schema；
- B-03 引导密钥方案；
- B-04 Secret Manager 方案；
- B-05 TLS 方案；
- B-06 SQL 参数日志脱敏/关闭策略；
- B-07 连接池模式；
- B-08a 5 个角色设计、成员与权限边界、NOBYPASSRLS；
- B-09a/B-10a/B-11a 函数模板、权限模板和测试场景的授权确认。

**B1 实施与验收：** 实际安装 pgcrypto、创建 5 个角色、创建函数、验证 `proconfig`、执行 REVOKE、验证权限矩阵、创建 RLS、执行 fail-closed 测试。**上述实施行为不得写成 G1 授权前必须完成的条件。**

---

## GD-06：B1 测试子集

**当前事实：** 总 452 条；已执行 0；通过 0；失败 0；跳过 0；NOT TESTED 452；真实 PG 0；Actions 0 次运行。

**建议 B1 必测类别与候选编号：**

| 类别 | 候选编号 | 说明 |
|---|---|---|
| 安全基础设施 | B1-02 新增用例 + 角色/扩展/权限查询 | 角色属性、pgcrypto、proconfig、REVOKE |
| 上下文 token | T-410、T-449、T-450 | TTL/语句时钟/volatility |
| 9 表约束 | T-01~T-15 中 9 表相关项、T-404~T-413 | 复合 FK/唯一键/生成列/任职触发器 |
| RLS/FORCE RLS | T-02、T-06、T-12、T-14 等 | 跨租户/跨项目/无上下文 |
| cp_audit_ro 方案 A | **T-272、T-451（A~E）** | 必测；方案 A |
| 权限/EXECUTE 拒绝 | T-238、T-303、T-353、T-414 | 只读/EXECUTE 拒绝 |
| 方案 B 导出 | T-452 | **条件测试，不纳入 B1 必测** |

**规则：**

- 以上候选需负责人冻结为 G1 授权附件；未冻结编号不得猜测归属。
- B1 不要求执行全部 452 条；B2/B3/P3 测试不得纳入 B1 验收。
- 静态设计审查不计为真实 PG 测试通过；不得虚构结果。

---

## GD-07：Design Gate

**当前状态：HOLD。草案不建议提前改为 PASS。**

若未来审议 PASS，建议明确：

- PASS 仅代表设计层完整/一致/可实施；
- PASS 不自动产生 G1 B1 授权；
- PASS 不授权 B2/B3；
- PASS 不表示 452 条测试已通过；
- PASS 不表示真实 PG 已验证。

**待负责人决定：** 保持 HOLD / 改为 PASS（需书面范围与依据）。

---

## 8. 待负责人签署的决策汇总

> 下表为草案编制时的历史状态（GD 建议待确认、SCOPE 仍 OPEN），仅作历史追溯；当前技术决定状态见本文件顶部“技术决定同步状态（2026-12-07）”。

| 编号 | 决策 | 当前状态 |
|---|---|---|
| GD-01 | 采用 G0/G1/G2 | 待确认 |
| GD-02 | `user_roles.supplier_id` | 待确认；SCOPE-OPEN-01 仍 OPEN |
| GD-03 | `companies` RLS | 待确认；SCOPE-OPEN-02 仍 OPEN |
| GD-04 | 冻结 9 表 | 待确认；SCOPE-OPEN-05 仍 OPEN |
| GD-05 | B1 前置拆分 | 待确认 |
| GD-06 | B1 测试子集 | 待冻结 |
| GD-07 | Design Gate | **HOLD** |

**本草案不构成批准；在负责人书面签署前，以上均为建议。**
