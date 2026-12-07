# Construction Design Gate 决策包

**任务编号：** CONSTRUCTION-AUDIT-FINAL-BASELINE-001  
**日期：** 2026-12-07  
**当前远程基线（本轮修改前）：** `2d4d3f29a6cb8f944c491efa6973cb06215079fc`
**性质：** 决策材料；**不构成实施授权，不宣布 Design Gate PASS**

---

## 0. CURRENT BASELINE UPDATE / 当前基线记录

| 时点 | SHA | 说明 |
|---|---|---|
| 审计执行时 | `10b0a83` | R16 尚未推送；原始审计基线 |
| 审计报告提交时 | `0d7ba5d` | 报告以 `b998785` 为父提交 |
| 发布后校准时 | `82a4598` | 校准报告提交；父提交 `0d7ba5d` |
| 决策包提交时 | `f22f832` | 父提交 `82a4598`；37 提交 / 133 文件 / 48 Markdown |
| 本轮修复前远程 main | `f1d040d` | 父提交 `f22f832`；38 提交 / 134 文件 / 49 Markdown / 31 Python / 15 TS+TSX |
| FINAL-004 复核基线 | `2d4d3f2` | 父提交 `f1d040d`；40 提交 / 136 文件 / 51 Markdown / 31 Python / 15 TS+TSX |
| 本次 HOLD 定向修订提交 | 见 `git log -1` | 设计/审计文档；Gate 仍为 HOLD，未 PASS |
| R16 历史 | `b998785` | 仍在当前 main 历史中 |

**Design Gate 当前状态：`HOLD`（负责人已作出，未 PASS；B1/B2/B3 未授权）。**

### 0.1 Design Gate 语义与实施授权分离（统一口径）

| 概念 | 含义 | 不允许的解释 |
|---|---|---|
| `PENDING_OWNER_REVIEW` | 尚未取得负责人正式决定 | 不能写成“默认通过”或“视为通过” |
| `HOLD` | 当前设计或实施前置未满足；**不批准任何数据库/ORM/迁移/DDL/DML/B2/B3 实施**；必须先关闭明确列出的阻断项 | 不能写成“有条件通过”或“先实施后补验证” |
| `PASS` | 必须由负责人书面确认，且必须注明范围（仅 B1 或明确列出的范围） | 不能自动推导出 B2/B3 授权 |
| 实施授权 | 独立于 Gate 结论的书面记录，至少包含允许目录、ORM/迁移、数据库角色、业务表、测试环境、验收标准、禁止范围 | 不能把“Gate PASS”等同于“全面开发授权” |

**当前统一结论：**

- Design Gate **尚未 PASS**；
- **没有 B1 实施授权**；
- **B1/B2/B3 均未获授权**；
- 当前只允许审计、复核和文档修正。

---

## A. R16 审查范围

审查对象：`docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md` 的 R16 章（R16-I01、R16-B01、R16-B02、R16-B03），以及 04/05/06/08 的相关修订。

### A.1 R16-I01：可信上下文

**设计摘要：**

- 拒绝以 `app.tenant_id` / `app.project_scope` GUC 作为授权依据。
- 使用 `security.app_context_secrets` + `security.app_contexts` 登记表。
- 服务端持有引导密钥；`fn_context_open` 校验密钥后签发事务绑定 token。
- token 绑定 `backend_pid + xact_id + session_user + expires_at`。
- `security.fn_current_*` 返回租户、项目范围、角色范围、管理员标志等。
- 无 token、过期 token、跨事务 token、跨连接池 token 均失败关闭。

**必须审查：**

1. 信任锚是否确实从“可伪造会话变量”转为“数据库凭据 + 独立引导密钥”。
2. 数据库是否仍**不独立证明** `user_id` 属于 `tenant_id` 或用户确有项目成员身份；该边界是否被明确承认。
3. token 的生成、存储、过期、回滚、连接池复用行为是否可测试。
4. `fn_context_open` 的授权对象、错误密钥处理、日志泄漏风险。

**测试证据：** T-404~T-418 全部 `NOT TESTED`。

### A.2 R16-B01：ActualCost 四层闭合

**设计摘要：**

- 四层：`reversal_requests` → `reversal_request_lines` → `actual_costs`（reversal）→ 原 normal fact。
- 即时触发器校验双向引用、同租户/同项目、键一致、状态一致。
- COMMIT 延迟约束触发器做最终闭合。
- 一 line 一 fact、一 fact 一 line；终态不得有 fact/指针。
- 并发同键依赖唯一约束，不依赖 `EXISTS`。

**测试证据：** T-419~T-433 全部 `NOT TESTED`。

### A.3 R16-B02：金额/数量方向与冻结

**设计摘要：**

- reversal 的 `amount` / `qty` 必须与原事实绝对值一致、方向相反。
- 已生成 fact 后，line 的金额/数量不可改；终态冻结。
- CHECK 与触发器双防线。

**测试证据：** T-434~T-452 全部 `NOT TESTED`。

### A.4 R16-B03：16 项幂等读回

**设计摘要：**

- 幂等读回必须比对完整 16 项参数（租户、来源、金额、数量、期间、项目、WBS/任务、币种、来源类型/ID、键等）。
- 参数不一致返回 409，不得覆盖或复用既有事实。
- 并发同键只有一个成功。

**风险：** 设计已写明，但没有任何真实 PG 执行；任一字段遗漏都可能导致重复记账。

### A.5 SECURITY DEFINER

**必须审查：**

- 函数 owner 是否为 `cp_migration`。
- `search_path` 是否固定为 `public, pg_temp`（或更严格）。
- `PUBLIC` 是否 `REVOKE ALL`，仅授予明确角色。
- 无权调用是否返回 fail-closed 哨兵（如 `TRUE` 阻止删除），而不是泄露事实。
- 是否校验调用者租户/项目上下文。
- 是否避免动态 SQL 与字符串拼接。

**测试证据：** T-304、T-409、T-414~T-418 全部 `NOT TESTED`。

### A.6 审计身份

**必须审查：**

- `audit_logs.actor_id` 的来源与可信度。
- 系统操作/迁移操作如何记录 actor。
- `cp_audit_ro` 只读、无 DML 的权限矩阵。
- 审计写入是否与业务同事务。
- 审计内容脱敏范围。

**测试证据：** T-28、T-29、T-64 全部 `NOT TESTED`。

### A.7 外键与数据隔离

**必须审查：**

- 58 条复合外键是否逐条有目标唯一键。
- U-01：`actual_costs` 的 `UNIQUE (tenant_id, id)` 是否在迁移中显式创建。
- 第三项目越权：`fn_check_transfer_header_freeze` 是否独立校验 OLD/NEW 两端项目。
- `user_roles` 有效任职触发器与离项撤销触发器。
- `projects.project_id` 生成列与 `UNIQUE (tenant_id, project_id)`。

**测试证据：** T-13、T-251~T-253 为静态 `DESIGN_PASS`；真实库 `NOT TESTED`。

---

## B. 必须确认的实施前置

> **范围说明：** B-01～B-11 是 B1 相关的准备、实施和验收条件，**不能将 11 项全部理解为 B1 启动前必须完成的真实环境验证**。各项实际阶段归属以 §B.1 为准：G0 只审查设计证据；G1 确认实施授权前置条件；B1 内完成真实数据库实施和相应验证。**B-09/B-10/B-11 的真实数据库验证属于 B1 验收，不是 G0 PASS 前置；B-02 实际安装扩展、B-08 实际创建角色属于 B1 实施。**

| # | 前置 | 状态 | 当前证据 | 需要确认 | 不满足的后果 |
|---|---|---|---|---|---|
| B-01 | PostgreSQL 版本 | **部分满足** | 本地容器 16.15；设计依赖 PG16（`NULLS NOT DISTINCT`、生成列、RLS） | 生产/测试库版本与扩展可用性 | 语法/语义不兼容，迁移失败 |
| B-02 | `pgcrypto` 扩展 | **未落地** | 未见创建记录 | 是否允许安装、schema 固定、`digest()` 可用 | `fn_context_open` 无法校验密钥，上下文方案 BLOCKED |
| B-03 | 引导密钥来源 | **未确认** | 文档要求“仅服务端持有” | 生成方式、长度、注入路径、轮换周期 | 密钥泄漏或无法轮换，上下文可被伪造 |
| B-04 | Secret Manager | **未落地** | 无 | 选用何种服务/文件权限；开发环境如何隔离 | 密钥进入 `.env`/镜像/日志，安全失效 |
| B-05 | TLS | **未确认** | 无 | 应用→PG、客户端→API 是否强制 TLS | 凭据/token 明文传输 |
| B-06 | SQL 参数日志 | **未确认** | 无 | 关闭 `log_statement`/`log_min_duration` 参数泄漏；审计日志脱敏 | 引导密钥/token 进入数据库日志 |
| B-07 | 连接池模式 | **未确认** | 无 | session vs transaction pooling；`RESET ALL` 策略 | token 跨请求复用或上下文残留 |
| B-08 | 数据库角色 | **未落地** | 设计有 cp_app/cp_worker/cp_audit_ro/cp_admin/cp_migration | 角色创建、成员继承、`BYPASSRLS` 禁止 | RLS 被绕过或 Worker 无权限 |
| B-09 | DEFINER 固定 search_path | **需实施验证** | 设计有要求，无函数 `proconfig` 证据 | 每个函数的 `proconfig` 审计 | 搜索路径劫持 |
| B-10 | REVOKE PUBLIC | **需实施验证** | 设计有要求，无实际授权矩阵 | 默认权限、schema USAGE、函数 EXECUTE | 任意角色可调用敏感函数 |
| B-11 | 失败关闭策略 | **未确认** | 设计有失败关闭矩阵，无运行证据 | 缺上下文/空 scope/无权调用的返回值 | 缺省放行导致越权 |

### B.1 G0 / G1 / B1 前置拆分（消除循环依赖）

| 条件 | G0 Design Gate | G1 B1 授权前 | B1 实施/验收 |
|---|---|---|---|
| B-01 PostgreSQL 版本 | 确认设计依赖 PG16 | 确认测试库版本与扩展可用性 | 实际建库/升级验证 |
| B-02a `pgcrypto` | 审设计依赖 | 确认允许安装、版本、schema | 实际 `CREATE EXTENSION`；验证函数可用 |
| B-03 引导密钥 | 审密钥模型 | 确认生成/长度/注入/轮换方案 | 实际注入与轮换演练 |
| B-04 Secret Manager | 审要求 | 选定服务/路径/权限/隔离 | 部署配置与演练 |
| B-05 TLS | 审强制要求 | 确认传输策略 | 实际强制并验证 |
| B-06 SQL 参数日志 | 审脱敏要求 | 确认关闭/脱敏策略 | 实际配置核验 |
| B-07 连接池 | 审 token 绑定要求 | 确认 session/transaction 模式 | 配置并验证不串用 |
| B-08a 数据库角色 | 静态审 5 角色/NOBYPASSRLS | 确认角色清单、成员、权限边界 | 实际 `CREATE ROLE`/GRANT；查 `pg_roles` |
| B-09a DEFINER search_path | 静态审 DDL/全限定 | 批准函数模板 | 创建函数；查 `pg_proc.proconfig` |
| B-10a REVOKE PUBLIC | 静态审 REVOKE/默认权限 | 批准权限模板 | 执行 REVOKE；查实际权限矩阵 |
| B-11a 失败关闭 | 审失败关闭矩阵 | 批准测试场景 | 创建 RLS/函数并执行真实 PG 测试 |

**规则：** G0 不要求“角色已创建、扩展已安装、proconfig 已存在”；这些分别属于 G1 授权范围和 B1 实施验收。把 B1 实施行为写成 G0 前置即为循环依赖。

**阶段边界统一口径（2026-12-07 技术决定，GD-05）：** G0 审查设计完整性、一致性、静态证据和 G0 阻断项；G1 确认实施环境、测试范围、备份/回滚、授权边界等实施前置条件；B1 获得单独授权后执行第一批真实数据库实施和验证；G2 基于真实执行证据验收。真实 PostgreSQL 验证不得删除，也不得仅因尚未执行就自动认定 G0 不通过。

**状态口径：** “设计已写明” ≠ “已落地”；“本地容器存在” ≠ “生产/测试环境已满足”。**当前判定：B-01 部分满足；B-02~B-11 均未落地/未确认/需实施验证。P0-04 保持 `OPEN / BLOCKED`。**

### B.2 技术负责人正式决定同步（2026-12-07）

> 本决策包中的 C-01~C-08 事项，已由技术负责人于 2026-12-07 在唯一主决策文件 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 中正式记录为技术决定（`TECHNICAL_DECISION_MADE`）。本文件保留原建议、证据与历史表述，不重写；当前技术决定状态与项目负责人签署状态以主文件为准。技术决定不等于项目负责人批准，也不等于实施。

| 本文件事项 | 主文件对应 | 技术决定状态（2026-12-07） | 项目负责人签署 |
|---|---|---|---|
| C-01 Design Gate | GD-07 | **维持 HOLD** | 待签署 |
| C-02 第一批 9 张核心表 | GD-04 / SCOPE-OPEN-05 | 批准冻结 9 张及迁移顺序 | 待签署 |
| C-03 `user_roles.supplier_id` | GD-02 / SCOPE-OPEN-01 | 批准 P0 可空列、不建 FK、P3 补 FK | 待签署 |
| C-04 `companies` RLS | GD-03 / SCOPE-OPEN-02 | 批准租户根自读 RLS；`cp_app` 无写权 | 待签署 |
| C-05 `audit_logs.actor_id` FK | SCOPE-OPEN-03 | 批准可空复合 FK + `ON DELETE SET NULL (actor_id)` | 待签署 |
| C-06 `idempotency_records` TTL | SCOPE-OPEN-04 | 批准 P0 不自动清理；P1 前定 TTL/归档/清理/保留 | 待签署 |
| C-07 PD-15 | 主文件第 4 节 | 批准库存表项目级 RLS；不授权库存/调拨实施 | 待签署 |
| C-08 真实 PostgreSQL 测试环境 | GD-05 / GD-06 | 未在本轮单独决定；保持 OPEN | 待签署 |

**状态边界：** 上述技术决定不改变 Design Gate `HOLD`、B1/B2/B3 `NOT AUTHORIZED`、452 条测试 `0 执行 / 452 NOT TESTED`、真实 PG 业务表 `0 张`。

---

## C. 必须由负责人决定的事项

> 以下每项均保持 OPEN；本决策包只给建议，不代替负责人决定。

### C-01 Design Gate：PASS / HOLD

| 项 | 内容 |
|---|---|
| 当前设计 | R16 已完成设计修订；452 条测试未执行；真实 PG 0 表 |
| 决策依据 | R15 曾判 INCOMPLETE；R16 修复了上下文真实性/四层闭合/金额数量/16 项幂等，但仍无真实执行证据 |
| 影响范围 | 是否允许进入 B1；影响全项目排期 |
| 推荐方案 | **负责人已作出 HOLD**：A 类阻断（SCOPE-OPEN-01/02/05、Gate/B1 流程与 452 口径）未关闭前不开放实施。B-02~B-08 属于 G1 授权前确认，B-02/B-08 的实际安装/创建属于 B1 实施，不作为 G0 PASS 条件。若未来改为 PASS，必须另行签发 G1 B1 实施授权；**PASS 不自动授权 B2/B3** |
| 不决策的后果 | 项目停在文档阶段；或贸然进入编码导致返工 |
| 验收条件 | 负责人书面结论；若未来 PASS，必须明确范围（仅 B1 或明确列出的范围）并另附 B1 实施授权记录 |

### C-02 第一批 9 张核心表是否批准

| 项 | 内容 |
|---|---|
| 当前设计 | `companies`、`users`、`roles`、`permissions`、`role_permissions`、`project_groups`、`projects`、`project_teams`、`user_roles` |
| 决策依据 | 14 Backlog CORE-04/06；`project_groups` 是 `projects.group_id` FK 的目标表；`user_roles` 依赖前三者 |
| 影响范围 | B1-03 迁移范围；后续所有项目级表 |
| 推荐方案 | 批准 9 张；冻结范围，新增/删减走变更决策 |
| 不决策的后果 | 迁移范围反复，FK 目标键缺失 |
| 验收条件 | 负责人确认 9 张清单；范围矩阵版本冻结 |

### C-03 `user_roles.supplier_id` 是否 P0 建可空列

| 项 | 内容 |
|---|---|
| 当前设计 | P0 建可空列、不建 FK；P3 建 `suppliers` 后补 `(tenant_id, supplier_id)` FK |
| 决策依据 | 05 §3.6.1 唯一键包含 `supplier_id`；P0 用户仅 internal |
| 影响范围 | `user_roles` 唯一键列数；P3 迁移 |
| 推荐方案 | P0 建空列无 FK，保持与 05 一致 |
| 不决策的后果 | 唯一键与设计不一致，P3 需重建索引 |
| 验收条件 | 迁移脚本与 05 §3.6.1 一致 |

### C-04 `companies` RLS 策略

| 项 | 内容 |
|---|---|
| 当前设计 | TENANT_ROOT 自读策略：`id = fn_current_tenant_id()`；`cp_app` 无 INSERT/UPDATE/DELETE |
| 决策依据 | 租户根不能使用 `tenant_id` 复合策略；公司主数据由迁移/管理员维护 |
| 影响范围 | 公司信息读取、租户切换 |
| 推荐方案 | 采用自读策略；写操作仅 `cp_migration`/受控管理员 |
| 不决策的后果 | 公司表可能全表可见或完全不可见 |
| 验收条件 | 无上下文 0 行；同租户可见；跨租户不可见 |

### C-05 `audit_logs.actor_id` 复合外键

| 项 | 内容 |
|---|---|
| 当前设计 | `actor_id` 可空；04 FK 清单未强制指向 `users` |
| 决策依据 | 审计需要可信 actor；系统操作可能无用户 |
| 影响范围 | 审计写入、用户删除、系统任务 |
| 推荐方案（技术决定已作出） | 增加可空 `(tenant_id, actor_id) → users(tenant_id, id)`，采用 `ON DELETE SET NULL (actor_id)`；`tenant_id` 保持 `NOT NULL`；`actor_id` 允许 `NULL`；系统操作允许 `actor_id = NULL`；不级联删除审计记录；真实 PostgreSQL 16 必须验证 |
| 不决策的后果 | actor 悬空或无法追溯 |
| 验收条件 | 系统 actor 允许 NULL；用户 actor 必须同租户存在 |

### C-06 `idempotency_records` TTL

| 项 | 内容 |
|---|---|
| 当前设计 | `(tenant_id, idempotency_key)` 唯一；无归档策略 |
| 决策依据 | 防止表无限增长；重放窗口需覆盖业务重试周期 |
| 影响范围 | 存储、幂等窗口、清理任务 |
| 推荐方案 | P0 不自动清理；P1 前定 30/90 天 TTL 与归档 |
| 不决策的后果 | 表膨胀或过早清理导致重复提交 |
| 验收条件 | TTL 写入设计文档并有清理任务测试 |

### C-07 PD-15：库存表项目级 RLS

| 项 | 内容 |
|---|---|
| 当前设计 | `stock_moves`/`stock_batches` 是否启用项目级 RLS 未决 |
| 决策依据 | 不启用则缺少数据库第二道防线；启用则跨项目调拨触发器需受控 DEFINER |
| 影响范围 | P3 库存/调拨；**不阻塞第一批 9 张核心表及其 RLS**；P0/B1 不创建库存表 |
| 推荐方案（技术决定已作出） | 启用项目级 RLS；不变量函数改为受控 SECURITY DEFINER。**实施条件：任何库存表/调拨/不变量函数实施之前，必须完成独立设计及测试审查；不授权库存或调拨实施** |
| 不决策的后果 | P3 设计无法冻结，跨项目调拨可能越权或误拒；不影响 B1 第一批 9 表 |
| 验收条件 | 决策记录 + 库存 RLS/触发器 SQL + 跨项目测试；不以 PD-15 阻塞 B1 |

### C-08 真实 PostgreSQL 测试环境

| 项 | 内容 |
|---|---|
| 当前设计 | 仅本地 Docker PG；无专用测试库/基线 |
| 决策依据 | 452 条测试必须在真实 PG 双会话执行；不能污染开发数据 |
| 影响范围 | 所有 P0-B 测试与 CI |
| 推荐方案 | 建独立测试库（容器或托管），固定 PG16 + pgcrypto；每次测试从空库迁移 |
| 不决策的后果 | 测试继续停留在文档；无法证明 RLS/触发器 |
| 验收条件 | 空库一键迁移；测试可重复；日志归档（日期/SHA/命令/通过数） |

---

## D. 下一阶段授权边界（本轮均不授权）

### D.0 阶段授权矩阵（当前事实）

| 阶段 | 名称 | 当前状态 |
|---|---|---|
| **G0** | Design Gate Review | `HOLD`（负责人已作出） |
| **G1** | B1 Implementation Authorization | `NOT AUTHORIZED`（须 G0 PASS 后单独签发） |
| **G2** | B1 Implementation Acceptance | 未开始（须 G1 授权 + B1 实施完成） |

| 阶段 | Design Gate | 实施授权 | 当前状态 |
|---|---|---|---|
| B1 数据库安全基础设施 + 第一批 9 表 | `HOLD` | **未签发** | **NOT AUTHORIZED** |
| B2 P0 核心功能 | 未审议 | **未签发** | **NOT AUTHORIZED** |
| B3 P1 进度纵向切片 | 未审议 | **未签发** | **NOT AUTHORIZED** |

> G0 PASS 与 G1 授权是两件事；即使 G0 PASS，没有 G1 记录也不得开始 B1。G1 授权不自动覆盖 B2/B3。

### D.1 B1：数据库安全基础设施 + 第一批 9 张表

| 项 | 内容 |
|---|---|
| 开始条件 | **G0 书面 PASS** + **G1 B1 实施授权记录** + B 类前置确认（B-01、B-02a、B-03~B-07、B-08a、B-09a/B-10a/B-11a）。**PD-15 不作为 B1 条件**；PD-15 技术决定已作出（库存表项目级 RLS），项目负责人签署待定，任何库存表/调拨/不变量函数实施前必须完成独立设计及测试审查。B-02 实际安装、B-08 实际建角色属于 B1 实施，不是启动前置 |
| 允许修改 | `apps/api/app/infrastructure/db/`、`apps/api/app/modules/core/`（仅模型/迁移相关）、`apps/api/alembic/versions/`、`apps/api/tests/`、必要的 `docs/engineering` 记录 |
| 禁止修改 | P1-P4 业务表/API；库存/调拨表；前端业务页面；生产配置 |
| 交付物 | `0001_security_context.py`、`0002_core_identity.py`、`0003_core_rls.py`；9 张表；RLS；30+ 真实测试 |
| 测试标准 | T-01~T-15、T-25~T-27、T-404~T-413 相关子集；T-272/T-451 必测；T-452 为方案 B 条件测试，不纳入 B1；无 Mock 替代 RLS/FK |
| 验收条件 | 空库 up/down；跨租户/跨项目拒绝；无上下文 0 行；角色/扩展/proconfig/REVOKE 查询；测试日志归档；G2 验收不要求全部 452 条 |

### D.2 B2：P0 核心功能

| 项 | 内容 |
|---|---|
| 开始条件 | B1 验收通过；**另行审议并签发 B2 实施授权**；认证/审计/Outbox 设计冻结 |
| 允许修改 | `apps/api/app/modules/core/{auth,projects,members,roles,audit,outbox}`、迁移、测试、最小前端登录/项目切换 |
| 禁止修改 | P1-P4 业务域；成本/库存/采购表 |
| 交付物 | 认证、RBAC、项目/成员/角色 API；审计/Outbox/幂等；最小前端；P0 验收报告 |
| 测试标准 | 12 类角色越权；跨租户/跨项目；审计不可变；Outbox 同事务/幂等消费 |
| 验收条件 | 公司-项目-成员-角色链路可演示；远程 CI 真实全绿；P0 退出条件逐项有证据 |

### D.3 B3：P1 进度管理纵向切片

| 项 | 内容 |
|---|---|
| 开始条件 | B2 验收通过；**另行审议并签发 B3 实施授权**；P0 退出条件全部满足 |
| 允许修改 | `apps/api/app/modules/progress/`（仅 WBS/Task 最小切片）、迁移、测试 |
| 禁止修改 | CPM 全量、甘特、周计划、成本/采购/库存 |
| 交付物 | `wbs`/`tasks` 最小迁移与 API；项目隔离/审计/事件测试 |
| 测试标准 | WBS 层级/编码唯一；跨项目拒绝；事件同事务 |
| 验收条件 | 纵向切片真实通过；不破坏 P0 权限/审计/事件；P1 启动评审通过 |

---

## E. 决策记录表（由项目负责人填写）

> 技术负责人已于 2026-12-07 在唯一主决策文件中作出技术决定（`TECHNICAL_DECISION_MADE`）；下表仍为项目负责人签署用，保持空白，不得由技术决定代替填写。

| 编号 | 事项 | 决定 | 日期 | 备注 |
|---|---|---|---|---|
| C-01 | Design Gate | ☐ PASS　☐ HOLD | | 若 PASS，注明范围 |
| C-02 | 第一批 9 表 | ☐ 批准　☐ 修改 | | |
| C-03 | `user_roles.supplier_id` | ☐ 建空列　☐ 不建 | | |
| C-04 | `companies` RLS | ☐ 自读　☐ 其他 | | |
| C-05 | `audit_logs.actor_id` FK | ☐ 加　☐ 不加 | | |
| C-06 | `idempotency_records` TTL | ☐ P0 不定　☐ 指定天数 | | |
| C-07 | PD-15 | ☐ 启用　☐ 不启用 | | |
| C-08 | 真实 PG 测试环境 | ☐ 批准方案　☐ 另议 | | |

---

## F. 结论

- Design Gate 当前为 **`HOLD`**（负责人已作出），**未 PASS**；技术负责人已于 2026-12-07 在唯一主决策文件中记录 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 的技术决定，但项目负责人签署仍待定，本轮不改变 Gate 状态。
- R16 已在远程可审查；但 452 条测试仍 0 执行，真实 PG 仍 0 张业务表。
- 第一批范围已由技术负责人于 2026-12-07 决定冻结为 9 张；第二批 5 张、第三批 3 张；PD-15 只影响 P3 库存/调拨，不阻塞第一批 9 表。项目负责人签署仍待定。
- **B1/B2/B3 均未授权**；即使 C-01 为 PASS，B1 仍需独立实施授权记录。
- 上一轮决策包基线为 `f22f832`；本轮修复前基线为 `f1d040d`；FINAL-004 复核基线为 `2d4d3f2`；本次 HOLD 修订提交见 `git log -1`。
- 在负责人书面决策与实施授权前，不得创建 ORM、迁移、数据库表或业务 API。
