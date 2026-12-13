# DEV-UNBLOCK-001｜开发启动清障与最小授权方案

**任务编号：** `DEV-UNBLOCK-001`
**报告性质：** 开发启动清障与实施规划（不是文档审计，不产生任何实施授权）
**执行基线：** `01b43aa28f485f330b12faa379cb5496ed559e71`
**生成日期：** 2026-12-13
**读取方式：** 本轮只读仓库与本地运行环境，未修改任何代码、设计文档、数据库对象或迁移；未提交、未推送。

---

## 0. 基线核对结果

| 核对项 | 实际结果 |
|---|---|
| 分支 | `main` |
| 本地 HEAD | `01b43aa28f485f330b12faa379cb5496ed559e71` |
| `origin/main`（fetch 后） | `01b43aa28f485f330b12faa379cb5496ed559e71` |
| 与指定基线是否一致 | **一致** |
| 远程是否存在基线之后的新提交 | **无**（`git rev-list --left-right --count origin/main...HEAD` = `0 0`） |
| 工作区状态 | clean（`git status --porcelain` 无输出） |
| 是否覆盖他人提交 / 强制推送 | 否，本轮未执行任何写入型 Git 操作 |

基线一致，无停止条件触发，继续执行清障盘点。

---

## 1. 当前真实开发基础情况（实测）

### 1.1 运行环境实测（本机）

| 对象 | 实测结果 |
|---|---|
| Docker Compose 服务 | 5 个容器全部 Up（api / postgres / redis / web / worker） |
| `GET /api/v1/health` | `{"status":"ok","app":"Construction PM","env":"development","version":"0.1.0"}` |
| `GET /api/v1/health/ready` | `{"status":"ok","dependencies":{"postgresql":"ok","redis":"ok"}}` |
| PostgreSQL | 16.15（alpine），可连接 |
| 数据库角色 | 仅 `construction` 一个业务登录角色，且 **superuser = true、bypassrls = true**；无 `cp_migration` / `cp_app` / `cp_worker` / `cp_audit_ro` |
| 业务表数量 | **0**（`pg_tables` 排除系统 schema 后计数 = 0） |
| `pgcrypto` | 可用但**未安装**（`installed_version` 为空） |
| GitHub Actions | `gh run list` 返回空数组 → **NOT RUN**（从未运行） |

### 1.2 代码基础（仓库实测）

| 层 | 已有 | 缺失 |
|---|---|---|
| 后端 `apps/api` | FastAPI 应用工厂与 lifespan、pydantic-settings 配置、统一异常结构、请求 ID 中间件、日志、`/health` 与 `/health/ready`、SQLAlchemy 2 异步引擎与会话工厂、Redis 客户端、本地附件存储抽象、Alembic 空迁移框架 | 全部业务 ORM 模型（`alembic/env.py` 中 `target_metadata = None`）、`alembic/versions/` 仅 `.gitkeep`、认证/授权中间件、任何业务路由 |
| Worker `apps/worker` | ARQ Worker 骨架、2 个基础设施任务、Redis 连接 | Outbox 消费、重试/死信、任何业务任务 |
| 前端 `apps/web` | Next.js 14.2 + TS strict + Tailwind + shadcn 基础组件（button/card）、`apiGet` 统一客户端与错误模型、首页、Vitest | 登录页、权限路由、菜单、TanStack Query、React Hook Form/Zod、任何业务页面 |
| 共享包 `packages/*` | 仅 `.gitkeep` 占位 | 共享类型、UI 组件库 |
| 基础设施 `infra/*` | 仅 `.gitkeep` 占位 | 数据库初始化 SQL、角色/权限脚本、备份脚本 |
| CI | `backend.yml`（ruff/mypy/alembic heads/pytest + compose 校验）、`frontend.yml` | **从未运行过**；无迁移升降级演练作业 |

### 1.3 结论

**工程骨架真实可用，业务实现为零。** 当前瓶颈不是"设计没写完"，而是"设计已完成但没有实施授权，因此一行业务代码都不能进"。除此之外，技术上没有不可逾越的障碍：数据库可跑、框架可跑、CI 配置已写好、真实 PG 就在本机。

---

## 2. 已完成且无需重复工作的事项

以下内容按本轮指令视为**已验收基线**，不再审查、不再整理、不再生成新文档：

| # | 事项 | 依据 |
|---|---|---|
| 1 | P0-A 工程基础设施（Monorepo、FastAPI、Next.js、ARQ、PG16、Redis、Compose、健康检查、错误结构、存储抽象） | `README.md` §9.1；`docs/engineering/P0_A_*` |
| 2 | 数据库设计 04（表类型、复合外键、RLS、上下文函数、角色体系） | `04_DATABASE_DESIGN.md` |
| 3 | 数据字典 05、RBAC 矩阵 06、业务规则 07/08/09、API/前端约定 10/11、测试策略 12、部署 13、Backlog 14、验收 15、未决 16 | `docs/engineering/` |
| 4 | D-10（`project_teams.role_id` 移除、FK-05 撤销）与范围矩阵同步 | 提交 `0c0eb99` / `50eb43e` / `01b43aa` |
| 5 | SCOPE-OPEN-05 有限冻结边界（仅名称/数量/迁移顺序） | 范围矩阵 §8/§9（2026-12-13 状态） |
| 6 | D-01/D-10/D-11/D-12 与 SCOPE-OPEN-01/02/05、PD-15 的负责人批准记录（签署凭证 `PENDING`） | 主决策文件 §2A.9.5/§2A.11/§3/第 4 节 |
| 7 | AUDIT-01 方案 A（`cp_audit_ro` 无 BYPASSRLS、只读、fail-closed） | `CP_AUDIT_ROLE_ACCESS_DECISION.md` |

本轮**未发现**影响实施的新的实质性矛盾。以下两处仅作登记，不影响开发：

- 04/05 中不存在"首批 9 张表"这一措辞，该枚举只出现在范围矩阵；这是表述位置差异，不是设计冲突。
- 工程文档统一为 **12 类角色**，范围矩阵写"168 个原子权限点"，06 未给出总数；数字口径差异需在实现时以 06 §5.1 原子清单为准（技术负责人可直接确定，见 §4 A-03）。

---

## 3. 真正阻止开发的事项

> 判定标准：**是否使"写代码 → 跑真实 PostgreSQL → 交付可运行功能"这条链路无法开始。**
> 只登记会实际卡住链路的事项；不影响当前模块正确性的事项一律登记为后续处理。

| 编号 | 问题 | 当前状态 | 是否阻止开发 |
|---|---|---|---|
| UNB-01 | **没有任何实施授权**：Design Gate `HOLD`、B1/B2/B3 全部 `NOT AUTHORIZED` | 真正阻塞 | **是（唯一硬阻塞）** |
| UNB-02 | 数据库无 `cp_migration/cp_app/cp_worker/cp_audit_ro` 角色，`pgcrypto` 未安装，无 `security` schema；当前连接账号是 superuser + bypassrls，无法验证 RLS 有效性 | 待授权（属 B1 范围） | 是（被 UNB-01 覆盖） |
| UNB-03 | 迁移框架 `target_metadata = None`、`alembic/versions` 为空 | 待实施 | 否（B1 内首个动作） |
| UNB-04 | `user_roles` 项目成员资格的数据库强制机制未决定（D-10 遗留） | 待决定 | 否（可先按应用层校验实施） |
| UNB-05 | CI 从未运行，无法用 CI 证明迁移可升降级 | 待环境确认 | 否（本机真实 PG 可替代，但需明示区别） |
| UNB-06 | 前端无认证/权限路由/菜单/数据层 | 待实施 | 否（依赖后端契约，可并行搭壳） |
| UNB-07 | 认证方案（JWT/刷新/验证码）与邮件服务商（OI-12）未落地 | 待实施 | 否（SMTP 抽象可解耦） |
| UNB-08 | 库存表项目级 RLS（PD-15）只在 P3 生效 | 已明确 | 否 |
| UNB-09 | 供应商域（P3）三段迁移、`supplier_id` 补 FK | 已明确（SCOPE-OPEN-01 已批准） | 否 |

**结论：全项目只有 1 个硬阻塞（UNB-01 实施授权）；其余均为"授权后可立即开工"的实施项。**

---

## 4. 技术负责人推荐决定（A 类，不需要项目负责人确认）

以下为普通技术选择，由技术负责人直接定案，本轮给出明确方案，不再提交讨论。

| 编号 | 事项 | 推荐方案 | 理由 | 不解决的后果 | 阻止开发 | 最晚决定时间 | 需负责人决定 |
|---|---|---|---|---|---|---|---|
| A-01 | 首批 9 表字段级实现口径 | SCOPE-OPEN-05 只冻结名称/数量/顺序；**字段、主键、外键、索引、约束一律按 04 §4–§6.5 与 05 §2–§3 现行设计实现**，实现中发现设计缺陷按变更流程登记，不擅自改设计 | 04/05 已是完整可实施设计，字段细节未被冻结不等于未设计 | 无字段口径则无法写 ORM | 否 | P0-B 第一个迁移提交前 | 否 |
| A-02 | 迁移与 ORM 组织方式 | 单 Alembic 迁移链、按批次拆 3 个迁移文件（001 安全基线+9 表、002 二批 5 表、003 三批 3 表）；ORM 按 `app/modules/<module>/models.py` 分模块，`alembic/env.py` 汇总 `Base.metadata`；RLS/触发器/权限用 `op.execute` 手写 SQL，不用 autogenerate 生成策略 | 策略与函数无法由 ORM 自动生成；按批次拆便于回滚 | 混用 autogenerate 会漏掉 RLS，产生"看似通过"的错误迁移 | 否 | 同上 | 否 |
| A-03 | 权限点数量口径 | 以 06 §5.1 原子清单为实现与种子数据来源；"168" 视为历史统计值，实现时以清单实际条数为准并回填 06 | 06 是权威矩阵，数字差异属统计口径 | 种子数据与文档不一致，权限缺失 | 否 | CORE-07 开工前 | 否 |
| A-04 | 上下文传递实现 | 每个请求事务开始时调用 `security.fn_context_open(...)`，随后 `SELECT set_config('app.context_token', :token, true)`；会话归还连接池前 `fn_context_close` + `RESET ALL`；`get_session` 依赖统一封装，业务代码不得直接设置 GUC | 04 §5.3.2 已规定该方式；集中封装避免遗漏 | 连接池复用导致跨请求租户串号（最高风险） | 否 | CORE-04 开工前 | 否 |
| A-05 | 有效成员关系校验落地方式（回应 UNB-04） | P0 按 06 §2 规则③由**应用服务层**在授权变更时校验（授予项目角色前检查 `project_teams` 存在 `left_at IS NULL` 行；离项时事务内 `revoked_at` 置位）；数据库层**不新增**触发器/外键/替代字段；另提供只读一致性巡检 SQL（返回孤儿授权行数，必须为 0）供 CI 与运维使用 | D-10 已明确 DB 强制机制须独立审议；06 规则③已把一致性责任给应用服务；巡检 SQL 提供可验证证据而不越界 | 若先建触发器等于擅自决定 D-10 遗留议题 | 否 | CORE-07 开工前 | 否（DB 强制机制本身仍待独立审议，不在本轮决定） |
| A-06 | 认证技术选型（回应 UNB-07） | P0 采用 JWT access（15 min）+ 刷新令牌（7 d，Redis 存储可撤销）+ 邮箱验证码；验证码发送走 `EmailSender` 抽象，开发/测试默认 `console` 后端，生产接 SMTP，OI-12 选型后替换适配器 | 避免邮件服务商未定阻塞登录开发 | 登录无法开发，CORE-05 停滞 | 否 | CORE-05 开工前 | 否 |
| A-07 | 前端数据层 | TanStack Query 作为服务端状态唯一来源，Zod 校验表单，权限控制用统一 `usePermission()` Hook + 路由守卫；菜单由后端 `GET /api/v1/me/permissions` 下发，前端不硬编码角色 | 11 文档已规定优先服务端查询缓存 | 前端重复实现权限判断，易越权 | 否 | CORE-05 接口冻结后 | 否 |
| A-08 | 测试分层与门禁 | 单测 + 真实 PG 集成测试（禁止 mock RLS/RBAC/迁移）；迁移升降级测试独立用例；CI 增加 `alembic upgrade head → downgrade base → upgrade head` 作业 | 12 §2 已禁 mock；README 明确"本地测试 ≠ CI 通过" | 用静态检查冒充 PG 验证，重复历史问题 | 否 | P0-B 首次测试提交前 | 否 |
| A-09 | CI 启用方式（回应 UNB-05） | 先在本机真实 PG16 完成验证并记录证据；CI 启用属于仓库环境动作，与 C-02 一并确认后执行 | 不因 CI 未启用而阻塞开发，但也不把本地通过写成 CI 通过 | 报告失真 | 否 | P0-B 首个迁移合并前 | 见 C-02 |
| A-10 | 后续处理登记（不阻塞） | OI-01/03/04/05/06/07/08/11/13/14/15 与 PD-01~PD-19（除已批者）全部登记为"阶段内不阻塞、进入对应模块前处理"；OI-09（ARQ vs Celery）与 OI-10（本地卷 vs MinIO）**已由 P0-A 实现事实解决**（ARQ 已落地、local 适配器已落地），标记 CLOSED-BY-IMPLEMENTATION | 避免把远期决策当成当前阻塞 | 无 | 否 | 不适用 | 否 |

---

## 5. 需要项目负责人决定的最小清单（C 类）

只保留真正涉及**授权边界、验收范围与数据安全**的三项，集中一次决定，不再拆轮次。

| 编号 | 决策事项 | 当前状态 | 推荐方案 | 推荐理由 | 不解决的后果 | 阻止开发 | 最晚决定时间 | 需负责人决定 |
|---|---|---|---|---|---|---|---|---|
| **C-01** | **是否签发 P0-B 实施授权（B1）**：允许创建数据库角色与 `security` schema、执行首批 9 表 DDL 与 RLS、编写 ORM 与 Alembic 业务迁移、创建业务表；范围限定为 B1 三批 17 张表 + 安全基线，不含任何业务功能 | 真正阻塞：Design Gate `HOLD`，B1/B2/B3 均 `NOT AUTHORIZED` | 在 Design Gate 上作出**范围限定的 PASS 或"限定放行"**，并在同一份书面决定中签发 B1 实施授权，明确：①允许 DDL/迁移/ORM；②允许 `cp_migration/cp_app/cp_worker/cp_audit_ro` 角色创建；③允许 `pgcrypto` 与 `security` schema；④B2/B3 仍不授权 | 这是全项目唯一硬阻塞；技术侧已无待解设计问题（D-10、SCOPE-OPEN-01/02/05、PD-15 均已批准，AUDIT-01 方案 A 已批准）；再拖延不产生新信息 | 项目永久停留在文档状态，0 张业务表、0 个 ORM、0 迁移 | **是** | P0-B 第一个迁移提交前（即下一轮开工前） | **是** |
| **C-02** | **P0-B 验收测试范围**：是否以"21 条 MUST 候选 + P0-B 新增真实 PG 集成测试"作为 B1 验收基线 | 待决定：D-01 已批准 21/3/3 候选分类，D-02（必须执行候选）尚未批准 | 批准 21 条中与首批 9 表相关的 11 条（T-001/003/004/005/009/010/011/012/025/027 与 T-404~T-413 上下文组）作为 B1 门禁，其余 10 条随 B2/B3 批次执行；同时新增迁移升降级与 6 类越权用例 | 与 15 §2 P0 验收、12 §3 门禁一致；避免"全部 21 条塞进 B1"导致批次失真 | B1 验收口径不明，测试写了也不算数 | 否（可先写测试，待口径确认后定门禁） | P0-B 首次集成测试提交前 | **是** |
| **C-03** | **CI 与远端环境启用**：是否启用 GitHub Actions 并在仓库中允许其运行（含 PostgreSQL/Redis service 容器与迁移演练作业） | 待确认：Actions 从未运行 | 启用现有 `backend.yml`/`frontend.yml`，新增 `migration.yml`（空库 upgrade/downgrade/再 upgrade） | 迁移正确性必须在干净库验证；本机验证不能替代 CI | 只能本机验证，交付证据等级不足 | 否 | P0-B 首次合并前 | **是**（涉及仓库权限与运行资源） |

> 说明：SCOPE-OPEN-03/04（审计 FK 与幂等 TTL）、PD-15（库存 RLS）、供应商域、多币种等**不属于当前阻塞**，已按"进入对应模块前处理"登记，不再向负责人重复提问。

---

## 6. P0-B 至 P1 开发计划

> 每个模块统一给出：前置条件 / 数据库任务 / 后端任务 / 前端任务 / 测试任务 / 可独立交付里程碑 / 可并行性。
> 编号沿用 14 Backlog（`P0-CORE-xx`、`P1-PRG-xx` 等）；B1 内新增任务以 `P0-B-xx` 标识。

### 6.1 P0-B：数据库与基础权限（B1，必须先做且基本串行）

#### P0-B-01 安全基线与数据库角色
- **前置**：C-01 授权。
- **数据库**：创建 `cp_migration`（owner，BYPASSRLS）、`cp_app`、`cp_worker`、`cp_audit_ro`（NOBYPASSRLS）；`security` schema；`CREATE EXTENSION pgcrypto`；`app_context_secrets`/`app_contexts`；`fn_context_open/close`、`fn_current_tenant_id/user_id/project_scope/is_company_admin/current_supplier_id`。
- **后端**：`app/infrastructure/context.py` 封装 A-04 流程；`Settings` 增加 `cp_app` 连接串与引导密钥读取。
- **前端**：无。
- **测试**：上下文 6 类 fail-closed 用例（缺 token/过期/跨事务/跨连接/空 scope/跨租户），`cp_admin` 与 PUBLIC 无 EXECUTE。
- **里程碑**：M-B1 = "以 `cp_app` 连接、无上下文查询返回 0 行；有上下文返回本租户行"。
- **并行性**：串行（一切前置）。

#### P0-B-02 首批 9 表（P0-CORE-04/06/07 的数据库部分）
- **前置**：P0-B-01。
- **数据库**：迁移 001——`companies → users → roles → permissions → role_permissions → project_groups → projects → project_teams → user_roles`；`projects.project_id` 生成列；`uq_pt_active` 部分唯一索引；复合外键按 04 §6.5（**FK-05 不建**）；RLS + FORCE RLS 全表启用；`cp_app` 按表授予 DML（`companies`/`permissions` 只读）。
- **后端**：`Base`、9 个 ORM 模型、`alembic/env.py` 注册 metadata、会话依赖接入上下文。
- **前端**：无。
- **测试**：迁移 upgrade/downgrade/upgrade；`\dt` 9 表；`pg_constraint` 目标唯一键；生成列恒等；RLS 隔离（跨租户/跨项目 0 行）；越权写 42501。
- **里程碑**：M-B2 = "空库一键迁移出 9 表且隔离测试全绿"。
- **并行性**：与 P0-B-03 可并行（同一迁移文件的测试与文档）。

#### P0-B-03 第二批 5 表与第三批 3 表
- **前置**：P0-B-02。
- **数据库**：迁移 002（`audit_logs`/`outbox_events`/`business_event_logs`/`document_sequences`/`idempotency_records`，含不可变触发器、状态白名单触发器、`cp_worker` 列级 UPDATE）、迁移 003（`attachments`/`import_jobs`/`import_errors`）。
- **后端**：对应 ORM 模型；`outbox` 与 `idempotency` 基础服务；附件元数据服务。
- **前端**：无。
- **测试**：不可变写入被拒、状态机白名单、幂等键冲突、编号并发唯一。
- **里程碑**：M-B3 = "17 张表全部可迁移，审计/幂等/编号行为测试通过"。
- **并行性**：002 与 003 两个迁移文件可由两人并行编写，但**同一时间只允许一个迁移 head**，合并时串行。

#### P0-B-04 种子与最小权限自检
- **前置**：P0-B-02。
- **数据库**：内置角色种子（12 类 × 权限点，按 A-03 口径）、演示租户与项目种子；`infra/scripts/verify_db_security.py` 迁移后自检（角色属性、RLS 启用、FORCE、策略数、不可变表无 UPDATE/DELETE）。
- **后端**：无业务接口。
- **测试**：自检脚本纳入 CI 与本地验收。
- **里程碑**：M-B4 = "迁移后自检全绿，任一安全项回退立即失败"。

### 6.2 P0-C：基础业务框架（B2，需单独授权，可与 P0-B-03 并行设计）

| 模块 | 前置 | 数据库 | 后端 | 前端 | 测试 | 独立里程碑 | 并行性 |
|---|---|---|---|---|---|---|---|
| P0-CORE-05 认证与上下文 | P0-B-01 | `users.password_hash` 使用；Redis 存刷新令牌 | 登录/刷新/登出/验证码、`get_current_user` 依赖、`/me/permissions`、`EmailSender`（console/SMTP） | 登录页、会话管理、401 跳转 | 登录/刷新/登出 E2E；验证码失败率与限流 | M-C1 = 可登录并拿到权限清单 | 先做，其余模块依赖 |
| P0-CORE-04 用户与组织 | P0-C1 | 无新表 | 用户 CRUD、状态变更、密码重置 | 用户列表/表单 | 权限点校验、越权 403 | M-C2 | 与 C3/C4 并行 |
| P0-CORE-06 项目与项目群 | P0-C1 | 无新表 | 项目群、项目 CRUD、项目切换 | 项目列表、项目切换器、驾驶舱空壳 | 项目级隔离、跨项目 0 行 | M-C3 | 与 C2/C4 并行 |
| P0-CORE-07 项目成员与授权 | P0-C3 | 无新表 | `project_teams` 任职增改、离项撤权事务（A-05）、`user_roles` 授予/撤销、一致性巡检 SQL | 成员管理、角色分配 | 规则①②④⑤、孤儿授权巡检为 0 | M-C4 | 与 C2/C3 并行 |
| P0-CORE-09 审计与 Outbox | P0-C3 | 已建表 | 审计写入切面（自动记录 actor/entity/request_id）、Outbox 发布、Worker 消费 | 审计日志查询页 | 只追加、Worker 重试/死信 | M-C5 | 可全程并行 |
| P0-CORE-10 序列与幂等 | P0-C3 | 已建表 | `Idempotency-Key` 中间件、单据号服务 | 无 | 重复提交返回同一结果 | M-C6 | 可全程并行 |
| P0-CORE-12 附件 | P0-C3 | 已建表 | 上传/下载/授权、`StorageInterface` 接元数据 | 附件组件 | 路径穿越 11 用例、授权越权 | M-C7 | 可全程并行 |
| P0-CORE-11 导入框架 | P0-C7 | 已建表 | 上传校验→确认两阶段、错误行落库 | 导入向导 | 两阶段、行级错误 | M-C8 | 依赖 C7 |
| P0-WEB 前端骨架 | 接口契约冻结 | 无 | OpenAPI 类型生成 | 布局/菜单/权限路由/表格与表单基座/TanStack Query/Zod | 组件测试、越权路由 | M-C9 | 从 M-C1 起即可并行 |

### 6.3 P1：核心业务模块（B3，需单独授权；每模块"设计已冻结 + 契约冻结"即可独立开工）

| 模块 | 前置 | 数据库 | 后端 | 前端 | 测试 | 里程碑 | 并行性 |
|---|---|---|---|---|---|---|---|
| P1-PRG 进度（CORE 12 项） | C-06 项目域完成 | `wbs/tasks/task_links/plan_baselines/baseline_items/weekly_commits/progress_reports/resource_demands` 8 表 | WBS 层级、Task/TaskLink、工作日历、CPM 纯函数与排程 API、Look-ahead/周承诺、进度报告/PPC | 甘特（OI-08 选型）、进度驾驶舱 | CPM 九类边界、200 工序 <500 ms | M-P1a = CPM 计算结果可复现 | 与成本/采购/物料并行 |
| P2-COST 成本 | C-06 | 成本 8 表 + 月结/现金流 | 归集、ActualCost 四层闭合、EVM、月结 | 成本台账、EVM 看板 | 幂等/冲正/月结、Decimal 禁 float | M-P1b | 与进度并行（共享项目/WBS 只读） |
| P3-PROC 采购 | 供应商三段迁移 | 供应商 + 采购单表 | 询价→订单→三单匹配 | 采购台 | 三单匹配链路真实 PG | M-P1c | 依赖供应商迁移 |
| P3-MAT 物料 | PD-15 库存 RLS 实施 | 物料/仓库/库存/调拨表 | 出入库、调拨 | 库存台 | 并发无超卖、无死锁 | M-P1d | 依赖 PD-15 落地 |
| P4-LOG 后勤 | C-06 | 机械/营地/实名/日志表 | 台班、营地、日志 | 后勤台 | 基础 CRUD 与权限 | M-P1e | 与采购/物料并行 |

> 不新增人为阶段：P0-B → P0-C → P1 三段即覆盖全部 Backlog，P2/P3/P4 编号沿用 14，不另立阶段名。

---

## 7. 可以并行执行的开发任务

| 并行组 | 任务 | 前提 |
|---|---|---|
| 组 1（授权后立即并行） | P0-B-02 迁移 001 / P0-B-04 种子与自检脚本 / P0-WEB 前端骨架（登录页与布局） | C-01 |
| 组 2 | P0-B-03 迁移 002 与 003 两个文件并行编写 | P0-B-02 合并后（迁移 head 单点） |
| 组 3（P0-C 内 5 路并行） | 用户与组织 / 项目与项目群 / 成员与授权 / 审计与 Outbox / 附件 | M-C1 认证可用 |
| 组 4 | 前端每个模块与对应后端接口并行（先冻结 OpenAPI 契约） | 对应后端契约冻结 |
| 组 5（P1 三路并行） | 进度 / 成本 / 后勤 | B3 授权 + 项目与 WBS 基座 |

串行约束（不可并行）：安全基线 → 迁移 001 → 迁移 002/003 → 认证 → 其余模块。

---

## 8. 开发顺序与验收标准

| 顺序 | 阶段 | 退出标准（必须全部满足，且**真实 PostgreSQL 16 执行**） |
|---|---|---|
| 1 | P0-B-01 安全基线 | 无上下文/过期/跨事务/跨连接查询均 0 行；`cp_app` 无法 DDL；`cp_admin`/PUBLIC 无上下文函数 EXECUTE |
| 2 | P0-B-02 首批 9 表 | 空库 `upgrade head` → `downgrade base` → `upgrade head` 三次成功；9 表存在；复合外键与目标唯一键与 04 §6.5 逐条一致（FK-05 不存在）；跨租户/跨项目 0 行；越权写 42501；`projects.project_id = id` |
| 3 | P0-B-03/04 二批三批与自检 | 17 表可迁移；不可变表无 UPDATE/DELETE；状态白名单生效；迁移后安全自检脚本退出码 0 |
| 4 | P0-C 框架 | 登录/刷新/登出 E2E 通过；`/me/permissions` 与 06 矩阵一致；成员离项后项目角色立即失效（应用层，含巡检 0 孤儿）；审计日志只追加；重复提交幂等；附件路径穿越 11 用例通过 |
| 5 | P1 模块 | 各模块按 15 §2 与 12 §3 门禁：后端覆盖率 ≥80%、core 权限模块 ≥90%；CPM 九类边界；成本 Decimal 禁 float；库存并发无超卖 |

**证据规则（不得违反）：** 本机验证与本机静态检查不得写成 CI 通过；CI 无运行记录时必须写 `NOT RUN`；设计测试计划 452 条在真实执行前一律 `NOT TESTED`。

---

## 9. 当前授权边界（本轮不得改变，报告如实记录）

| 项目 | 状态 |
|---|---|
| GD-06 / GD-07 | `DEFER` / `HOLD` |
| G0 / Design Gate | `HOLD`（未 PASS） |
| B1 / B2 / B3 | `NOT AUTHORIZED` |
| ORM / Alembic 业务迁移 | `NOT AUTHORIZED` |
| DDL / DML | `NOT AUTHORIZED` |
| 真实 PG 业务表 / ORM / 迁移 | `0 / 0 / 0` |
| 452 条设计测试 | `0 执行 / 452 NOT TESTED` |
| SCOPE-OPEN-01/02/05、PD-15 | 已批准（2026-12-13），签署凭证 `PENDING`，**非 CLOSED** |
| SCOPE-OPEN-03/04 | 签署待定，非 CLOSED |
| 本轮实际动作 | 只读分析 + 生成本报告；未改代码、未建表、未迁移、未提交、未推送 |

---

## 10. 下一轮可以直接执行的开发任务

**若 C-01 获批（推荐路径），下一轮按下列顺序直接开工，不再讨论设计：**

1. **P0-B-01**：编写 `infra/scripts/init_db_roles.sql` 与 `alembic/versions/001_security_baseline.py`，在本机 PG16 执行并留存 `psql` 证据（角色属性、`pgcrypto` 版本、函数 EXECUTE 授权）。
2. **P0-B-02**：`app/db/base.py` + 9 个 ORM 模型 + 迁移 `001` 的 9 表部分；跑通 upgrade/downgrade/upgrade。
3. **P0-B-04**：`infra/scripts/verify_db_security.py` + 12 类角色与权限点种子。
4. **P0-WEB**：登录页骨架与布局（无后端依赖部分），与 2、3 并行。
5. 提交前跑：`ruff check`、`mypy app`、`pytest`（真实 PG）、`alembic upgrade/downgrade`、`git diff --check`。

**若 C-01 未获批**，下一轮只能执行第 4 项中不触及数据库的前端骨架，以及 A-02/A-05 的方案细化，不得创建任何 ORM 或迁移。

---

## 11. 未解决事项登记（后续处理，不阻塞当前开发）

| 编号 | 事项 | 处理时点 |
|---|---|---|
| UNB-04 | 有效成员关系**数据库层**强制机制（D-10 独立议题） | P0-C 结束后独立审议；P0 期间按 A-05 应用层校验 + 巡检 |
| OI-08 | 甘特组件选型 | P1-PRG 第 1 周 |
| OI-11 | 审批设计器 | P0 后段 / P2 |
| OI-12 | 邮件服务商 | 生产前（P0 用 console 后端） |
| OI-13 / OI-14 | 生产服务器/域名/备份、数据保留年限 | 上线前 |
| SCOPE-OPEN-03/04 | 审计 FK 与幂等 TTL 签署 | B2 前 |
| PD-01~PD-19（除已批者） | 业务规则 | 对应模块开工前 |
| CI | 当前 `NOT RUN` | C-03 确认后启用 |

---

**本报告不构成任何实施授权。** 除 C-01/C-02/C-03 外，技术侧无待决事项；一旦授权，可按下表直接进入编码。
