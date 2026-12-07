# Construction 项目全量现状审计报告

**审计任务编号：** CONSTRUCTION-FULL-AUDIT-001  
**审计日期：** 2026-12-07  
**审计性质：** 只读（READ-ONLY）全量现状审计  
**审计执行人：** WorkBuddy  
**最终审议人：** ChatGPT（项目技术负责人）

---

## CURRENT BASELINE UPDATE / 最终基线（2026-12-07）

> 本节记录最新远程基线；历史 SHA 与历史时点描述全部保留。

**本轮修复前远程 main：** `f1d040d905d46064b07520f505c6667c45c695d7`（父 `f22f832`；38 提交 / 134 文件；Markdown 49、Python 31、TS/TSX 15）。本轮最终修复提交见 `git log -1`。

| 项 | 值 |
|---|---|
| 上一轮决策包基线 | `f22f8329316c9ed73e90e382f3cd58d9da280410`（37 / 133） |
| 本轮修复前远程 main | `f1d040d905d46064b07520f505c6667c45c695d7`（38 / 134） |
| f1d040d 的直接父提交 | `f22f8329316c9ed73e90e382f3cd58d9da280410` |
| 提交总数 / 受控文件 | 38 / 134（本任务开始时） |
| 时点链 | 审计 `10b0a83` → 报告 `0d7ba5d` → 校准 `82a4598` → 决策包 `f22f832` → 本轮修复前 `f1d040d` → 本轮修复提交（见 git log -1） |
| R16 历史 | 仍在当前 main 中（`b998785` 为祖先） |
| 审计文档 | 10 份位于 `docs/audit/20261207/` |

---

## POST-AUDIT UPDATE / 发布后状态校准（2026-12-07）

> 本节为报告发布后的状态校准，**不删除、不篡改原审计时点记录**。原文中“远程 HEAD = 10b0a83、R16 未推送、本地领先 5 个提交”仅代表审计执行时点。

- 原审计执行时远程 HEAD：`10b0a83`；R16 五个提交尚未推送。
- 审计报告提交：`0d7ba5d`，其**直接父提交为 `b998785`**。
- R16 五个提交已全部进入远程 `main`：`10b0a83 → 15cbfea → 2e543a5 → 1ea31ce → f9a0944 → b998785 → 0d7ba5d`。
- 首次发布后校准提交时远程 HEAD：`0d7ba5d4982a48431ea98f333ac2eb342ed91b09`；提交总数 35；受控文件 130。决策包提交时（上一轮基线）为 `f22f832`（37 / 133）；本轮修复前为 `f1d040d`（38 / 134），见上方 CURRENT BASELINE UPDATE。
- 问题状态：`P1-10`（本地未推送）**CLOSED**；`P2-01`（README 状态过期）**CLOSED**；`N-01`（领先远程 5 个提交）**CLOSED**；`P2-03`/`N-02`（R16 最终 HEAD 未记录）**SUPERSEDED**（由本校准报告记录）。
- 当前台账：**OPEN 31 / CLOSED 2 / SUPERSEDED 1**；`BLOCKED` 1（P0-04）。
- 仍有效的结论：真实 PG 0 张业务表、0 ORM、0 迁移、448 条 P0-B 测试 0 执行、Design Gate 未 PASS。
- `P0-01` 仍为 **OPEN**：阻断原因已从“R16 未推送”收敛为“**负责人尚未审查并给出 Design Gate 结论**”；不得因远程同步而宣布 PASS。

---

## 0. 审计元数据与证据等级

| 项 | 值 |
|---|---|
| 本次审计基线（工作副本） | `main` @ `b99878590b0aa2e6e241aaafb6014a1a7d649898`（2026-12-07 12:45:53 +0800） |
| 远程 `origin/main` 实际 HEAD | `10b0a83860b3db89e4a3f6c059ef5b425b7b66e2` |
| 本地与远程关系 | 本地领先远程 5 个提交、落后 0 个提交（`git rev-list --left-right --count` = `0 5`） |
| 远程分支 | 仅 `main`（`git ls-remote --heads origin` 实测） |
| 标签 | 无 |
| 提交总数 | 34 |
| 受版本控制文件 | 124 |
| 工作区 | clean（`git status --porcelain` 为空） |
| 审计扫描范围 | 34/34 提交、124/124 受控文件、6 个运行容器、真实 PostgreSQL 16 空库、真实 Redis |
| 报告生成位置 | `D:\construction-audit-20261207\`（仓库外部，未修改仓库文件） |

**证据标记约定：**

- `FACT`：本次实测或可直接复核的事实。
- `DOC`：仓库文档中的陈述，未独立验证。
- `NOT TESTED`：仓库中只有设计/计划，没有任何真实执行证据。
- `UNVERIFIED`：无法从当前环境确认（如 GitHub Actions 远程运行结果）。
- `ENVIRONMENT UNAVAILABLE`：工具或权限不可用。

**重要基线说明（FACT）：** 本次审计读取的是本地工作副本 `b998785`，该提交包含 Round 16 的 5 个设计修订提交，**尚未推送到远程**。若只读取 GitHub 远程仓库，可见基线是 `10b0a83`（Round 15 结束），不包含 Round 16 的上下文真实性方案与 ActualCost 四层闭合修订。两者差异为 9 份 Markdown 文档，不是代码差异。

---

## 1. 项目最初要解决的问题

**FACT（来自 `2026-11-30_103000-construction-pm-plan.md`）：**

项目目标是为施工企业建设一套**多项目工程建设管理系统**，覆盖公司 → 项目群 → 项目 → WBS 四级，打通五大业务域：

1. 进度（WBS、CPM、Last Planner 周计划、PPC）。
2. 成本（定额/清单、预算、实际成本归集、EVM、现金流、变更签证）。
3. 采购（供应商、需求、询价、合同、订单、收货、结算）。
4. 物料（物料主数据、仓库、批次、收发存、领料、损耗）。
5. 后勤（机械台班、到货预约、营地、实名制、施工日志）。

核心数据主线为：

> 进度需求 → 资源需求曲线 → 采购 → 收货入库 → 领料/台班 → 成本归集 → EVM 对比

产品定位为**单企业（施工方视角）多项目 Web 管理系统**，MVP 出口在 P3 末（采购 + 物料），P4/P5 为后勤与增强。

**技术选型结论（FACT）：** 自建，不采用 OpenConstructionERP 代码（AGPL 传染），但借鉴其模块拆分与 GB 50500/定额思路；技术栈为 FastAPI + Next.js + PostgreSQL + Redis + Docker + pnpm。

---

## 2. 仓库结构（FACT）

### 2.1 一级目录

| 目录/文件 | 用途 | 状态 |
|---|---|---|
| `apps/api/` | FastAPI 后端、Alembic、测试 | 已有可运行骨架，无业务模块 |
| `apps/web/` | Next.js 14 前端 | 已有可运行骨架，仅首页 |
| `apps/worker/` | ARQ 后台任务 | 已有 2 个基础设施验证任务 |
| `packages/` | `shared`/`ui`/`config` 前端共享包 | **空占位**（仅 `.gitkeep`） |
| `infra/` | `docker`/`scripts` 基础设施 | **空占位**（仅 `.gitkeep`） |
| `storage/` | 本地附件存储根目录 | 仅 `.gitkeep`，数据不提交 |
| `docs/engineering/` | 16 份工程基线文档 + 12 份 ADR + 9 份阶段/评审报告 | 文档主体 |
| `.github/workflows/` | 后端、前端 CI | 已创建，远程执行状态 UNVERIFIED |
| `docker-compose.yml` | 本地 5 服务编排 | 已实测运行 |
| 根文档 | `README.md`、`2026-11-30_...plan.md` | 存在，README 状态描述已过期 |

### 2.2 关键子目录

| 路径 | 内容 |
|---|---|
| `apps/api/app/core/` | 配置、日志、异常、请求上下文、应用状态 |
| `apps/api/app/api/` | 仅 `health.py`（`/health`、`/health/ready`） |
| `apps/api/app/infrastructure/` | SQLAlchemy 异步引擎、Redis 客户端、本地存储适配器 |
| `apps/api/app/modules/` | **仅 `__init__.py` 说明文字，无任何业务模块代码** |
| `apps/api/alembic/versions/` | **仅 `.gitkeep`，零迁移脚本** |
| `apps/api/tests/` | 4 个测试文件、21 个用例 |
| `apps/web/src/app/` | layout、page、loading、error、not-found |
| `apps/web/src/components/ui/` | button、card |
| `apps/web/src/lib/` | `api-client.ts`、`utils.ts` |
| `apps/worker/app/` | settings、logging、tasks、main |
| `docs/engineering/ADR/` | ADR-001 至 ADR-012，状态全部 Proposed |

### 2.3 文件构成（FACT）

| 类型 | 数量 |
|---|---:|
| `.md` | 39 |
| `.py` | 31 |
| `.tsx` | 9 |
| `.ts` | 6 |
| `.gitkeep` | 8 |
| `.json` | 5 |
| `.yml` | 3 |
| 其他配置 | 约 20 |

代码规模实测（排除 `.venv`、缓存目录）：

- Python：31 个文件、879 行。
- TypeScript/TSX（`apps/web/src` + `apps/web/tests`）：13 个文件、321 行。

**结论（FACT）：** 代码总量约 1200 行，全部是工程骨架与基础设施验证代码，**没有任何业务领域代码**。

---

## 3. 技术栈现状

| 层 | 声明/实际 | 证据 | 状态 |
|---|---|---|---|
| 后端 | Python 3.12 + FastAPI 0.165.1 + SQLAlchemy 2.0.59 + Alembic 1.20.1 + Pydantic 2.14.4 | `apps/api/requirements-lock.txt`、实际运行 | 已落地（仅基础设施） |
| 前端 | Next.js 14.2.33 + React 18.3.1 + TypeScript 5.7.3 + Tailwind 3.4.17 + shadcn 风格组件 | `apps/web/package.json`、`next build` 历史证据 | 已落地（仅脚手架） |
| 数据库 | PostgreSQL 16.15 | 容器实测 `SELECT version()` | 已运行，**0 张业务表** |
| 缓存/队列 | Redis 7.4.11 + ARQ 0.28.0 | 容器实测 ping、Worker 测试 | 已运行 |
| 图表 | ECharts 5 | 文档规划 | **未安装、未使用** |
| 甘特 | 未定（vis-timeline / frappe-gantt / dhtmlx） | ADR-008 Proposed | **未选型** |
| 对象存储 | 本地卷已实现；MinIO 仅接口预留 | `storage/local.py` | 部分实现 |
| 部署 | Docker Compose 本地 5 服务 | 容器实测 | 本地可运行；无 staging/production |
| CI | GitHub Actions 两个工作流 | `.github/workflows/*.yml` | 文件存在；远程运行 UNVERIFIED |

---

## 4. 程序代码现状逐项核查

| 项目 | 是否存在 | 是否实现 | 调用关系 | 业务逻辑 | 测试 | 可证明运行 |
|---|---|---|---|---|---|---|
| 应用入口/生命周期 | 是 | 是 | 是 | 否（仅启动/关闭） | 间接 | 是（容器运行） |
| 配置管理 | 是 | 是 | 是 | 校验/解析 | 4 用例 | 是 |
| 结构化日志+脱敏 | 是 | 是 | 是 | 脱敏规则 | 间接 | 是（代码审查） |
| 统一异常处理 | 是 | 是 | 是 | 错误结构 | 404 用例 | 是 |
| 健康检查 | 是 | 是 | 是 | 真实 PG/Redis 探测 | 4 用例 | 是（HTTP 实测） |
| 异步 DB 引擎/会话 | 是 | 是 | 是 | 仅连接 | 真实连接测试 | 是 |
| Redis 客户端 | 是 | 是 | 是 | 仅连接 | 真实读写测试 | 是 |
| 本地附件存储 | 是 | 是 | 是 | 路径穿越防护 | 11 用例 | 是 |
| ARQ Worker | 是 | 是 | 是 | 2 个验证任务 | 3 用例 | 是（真实 Redis 消费） |
| 前端首页/API Client | 是 | 是 | 是 | 健康检查调用 | 4 用例 | 是（HTTP 200） |
| **认证/JWT/验证码** | **否** | **否** | - | - | - | - |
| **RBAC/权限中间件** | **否** | **否** | - | - | - | - |
| **多租户/项目上下文** | **否** | **否** | - | - | - | - |
| **业务 ORM 模型** | **否** | **否** | - | - | - | - |
| **业务 API** | **否** | **否** | - | - | - | - |
| **Outbox/事件消费者** | **否** | **否** | - | - | - | - |
| **审计日志业务表** | **否** | **否** | - | - | - | - |
| **附件元数据/上传 API** | **否** | **否** | - | - | - | - |
| **导入框架** | **否** | **否** | - | - | - | - |
| **CPM/EVM/成本算法** | **否** | **否** | - | - | - | - |
| **前端业务页面** | **否** | **否** | - | - | - | - |

**关键判定（FACT）：** 仓库中不存在任何“占位到实现”的中间态业务代码；`apps/api/app/modules/` 只有说明文件，`alembic/versions/` 只有 `.gitkeep`。因此，任何“业务模块已完成”的表述都不成立。

---

## 5. 数据库现状：四个层次必须分开

审计要求区分“设计文档中的数据库 / ORM 中的数据库 / 迁移脚本中的数据库 / 真实 PG 中的数据库”。实测结果如下：

| 层次 | 内容 | 证据 | 状态 |
|---|---|---|---|
| 设计文档 | 57 个实体小节、约 60+ 张表；58 条复合外键静态清单；RLS 策略设计；触发器/函数设计 | `docs/engineering/04_DATABASE_DESIGN.md`（234 KB）、`05_DATA_DICTIONARY.md`（49 KB） | **DESIGN COMPLETE（逻辑层）** |
| 代表性 DDL | 文档中仅 9 个 `CREATE TABLE` 示例、15 个 `CREATE POLICY`、18 个 `CREATE TRIGGER`、29 个 `CREATE FUNCTION` 文本 | 对 04 文档的文本统计 | **示例级，不是全量可执行 DDL** |
| ORM 模型 | **0 个** | `apps/api/app/modules/__init__.py` 仅说明文字 | **NOT STARTED** |
| Alembic 迁移 | **0 个**（只有 `.gitkeep`）；`target_metadata = None` | `apps/api/alembic/env.py:22`、`alembic/versions/` | **NOT STARTED** |
| 真实 PostgreSQL | 0 张非系统表 | `docker exec ... psql -c "\dt"` → “Did not find any relations”；`information_schema` 计数 = 0 | **空库** |
| 真实 Redis | 7.4.11 可 ping、可读写 | 本次实测 | 运行中 |

### 5.1 设计层数据库要点（DOC）

- 统一以 `companies.id = tenant_id` 为租户根。
- 项目级业务表统一 `tenant_id + project_id`；`projects.project_id` 为 `GENERATED ALWAYS AS (id) STORED`。
- 金额 `numeric(18,2)`，单价/数量 `numeric(18,4)`，Python 用 `Decimal`。
- 事实表不可变：`actual_costs`、`stock_moves`、`audit_logs`、`business_event_logs`、`outbox_events`。
- 复合外键防跨租户/跨项目引用；清单共 58 条（R13 重新计数）。
- RLS 方案 A 单策略（tenant AND project），`FORCE ROW LEVEL SECURITY`。
- R16 将授权上下文从“`app.*` GUC”改为“受保护登记表 + 引导密钥 + 事务绑定 token”。

### 5.2 数据库设计层的已知缺口（DOC + FACT）

1. **无全量 DDL。** 04 文档 234 KB，但 `CREATE TABLE` 文本只有 9 处，远少于 57 个实体小节覆盖的表数量；多数表只有字段/约束描述，没有可直接执行的完整建表语句。
2. **58 条外键只是静态清单**，没有在任何真实 PostgreSQL 上创建验证；全部标记 `NOT TESTED`。
3. **U-01 已知缺口：** `actual_costs` 需要显式 `UNIQUE (tenant_id, id)` 才能作为 3 条复合外键的目标键；05 §10 已补登记（`05_DATA_DICTIONARY.md:520`），但真实索引尚不存在。
4. **R16 上下文方案依赖 `pgcrypto`、引导密钥、secret manager、TLS、关闭 SQL 参数日志**；文档明确“不具备时实施标记 BLOCKED”。
5. **无初始化数据**（权限点、内置角色、编号规则、字典表均未落库）。

---

## 6. 业务功能现状清单

说明：以下“设计状态”指文档是否有明确规则；“实现状态”指是否有代码；“测试状态”指是否有真实执行证据。**设计完成不等于实现，实现不等于测试。**

| # | 功能 | 设计状态 | 实现状态 | 测试状态 | 关联设计文档 | 关联代码/表/API |
|---|---|---|---|---|---|---|
| 1 | 项目管理 | 设计完成 | 未实现 | NOT TESTED | 04 §6.2、05 §3.5、14 P0-CORE-06 | 无 ORM/API |
| 2 | 组织与用户管理 | 设计完成 | 未实现 | NOT TESTED | 05 §3.1-3.2、14 P0-CORE-04 | 无 |
| 3 | RBAC 权限管理 | 设计完成（168 个原子权限点、13 类角色） | 未实现 | NOT TESTED | 06、14 P0-CORE-07 | 无 |
| 4 | 多项目数据隔离 | 设计完成（RLS + 复合 FK） | 未实现 | NOT TESTED | 04 §5、06 §9 | 无 |
| 5 | 合同管理 | 设计完成 | 未实现 | NOT TESTED | 05 §5.9、§6.4 | 无 |
| 6 | 采购管理 | 设计完成 | 未实现 | NOT TESTED | 07 §3、05 §6 | 无 |
| 7 | 材料管理 | 设计完成 | 未实现 | NOT TESTED | 05 §7.1-7.2 | 无 |
| 8 | 仓库管理 | 设计完成（公司仓/项目仓） | 未实现 | NOT TESTED | 04 §6.6、05 §7.3 | 无 |
| 9 | 库存管理 | 设计完成（批次/冻结/负库存禁止） | 未实现 | NOT TESTED | 07 §4、05 §7.4-7.5 | 无 |
| 10 | 出入库管理 | 设计完成 | 未实现 | NOT TESTED | 05 §7.5、07 §4 | 无 |
| 11 | 项目材料调拨 | 设计完成（R15/R16 重点修订） | 未实现 | NOT TESTED | 04 §6.6.4-6.6.5、05 §7.5.1-7.5.3 | 无 |
| 12 | 施工及业务过程管理 | 设计完成（WBS/CPM/周计划） | 未实现 | NOT TESTED | 07 §2、09 | 无 |
| 13 | 成本归集 | 设计完成（R16 四层闭合） | 未实现 | NOT TESTED | 08、05 §5.5 | 无 |
| 14 | 实际成本核算 | 设计完成 | 未实现 | NOT TESTED | 08 §3-§4 | 无 |
| 15 | 财务相关数据管理 | 设计完成（现金流、付款、期间关账） | 未实现 | NOT TESTED | 08 §5、05 §5.7 | 无 |
| 16 | 报表及统计分析 | 设计完成（EVM/驾驶舱页面） | 未实现 | NOT TESTED | 11 §2、§5 | 无 |
| 17 | 审批与业务状态管理 | 设计完成（状态机+审批实例） | 未实现 | NOT TESTED | 07 §7、ADR-011 | 无 |
| 18 | 操作日志及审计 | 设计完成（不可变 AuditLog） | 未实现 | NOT TESTED | 04 §5.1.1、05 §3.7 | 无 |
| 19 | 附件与导入 | 存储适配器已实现；元数据/导入未实现 | 部分实现 | 存储 11 用例通过；其余 NOT TESTED | ADR-010、14 P0-CORE-11/12 | `storage/local.py` |

**结论（FACT）：** 业务功能 19 项中，18 项只有设计，0 项有业务实现，0 项有业务测试；“附件与导入”只有存储适配器这一基础设施能力被实现和测试。

---

## 7. 安全现状：设计层 vs 代码层

| 安全主题 | 设计层 | 代码层 | 真实验证 | 判定 |
|---|---|---|---|---|
| 身份认证（JWT/Refresh/验证码） | 规范已写 | **无** | 无 | **DESIGN ONLY** |
| RBAC 权限点 | 168 个原子权限点、13 类角色 | **无** | 无 | **DESIGN ONLY** |
| 多租户隔离 | `tenant_id` + RLS | **无** | 无 | **DESIGN ONLY** |
| 多项目隔离 | `project_id` + RLS + 复合 FK | **无** | 无 | **DESIGN ONLY** |
| 水平/垂直越权 | 失败关闭矩阵、U1-U6 判定矩阵 | **无** | 无 | **DESIGN ONLY** |
| 不可变事实保护 | 权限矩阵 + 触发器 | **无** | 无 | **DESIGN ONLY** |
| 敏感信息脱敏 | 日志脱敏规则 | 已实现（`core/logging.py`） | 代码审查 | **IMPLEMENTED（仅日志）** |
| 密钥管理 | `.env` 不提交；生产用密钥管理 | `.env.example` 占位密码；`.env` 被忽略 | `git ls-files` 确认未跟踪 | **PARTIAL** |
| SQL 注入 | ORM/参数化规范 | 仅 `text("SELECT 1")` | 无业务查询 | N/A |
| 审计日志 | 只增不改 | **无** | 无 | **DESIGN ONLY** |
| API 安全 | 统一错误结构、request_id | 404/500 处理已实现 | 4 用例 | **PARTIAL** |
| 数据库访问权限 | cp_app/cp_worker/cp_admin/cp_migration 角色矩阵 | **无数据库角色创建** | 无 | **DESIGN ONLY** |

**关键判定（FACT）：** 当前代码层唯一可验证的安全能力是“日志脱敏 + 统一错误响应 + 本地存储路径穿越防护”。所有与业务授权、租户隔离、不可变事实相关的安全措施，都只存在于文档中，且**没有一条在真实 PostgreSQL 上执行过**。

---

## 8. 测试与质量现状

### 8.1 本次实测结果（FACT）

| 套件 | 命令 | 结果 |
|---|---|---|
| 后端 pytest | `apps/api/.venv\Scripts\python.exe -m pytest -q` | **21 passed**（0 failed / 0 skipped） |
| Worker pytest | `..\api\.venv\Scripts\python.exe -m pytest -q` | **3 passed** |
| 前端 Vitest | `apps/web\node_modules\.bin\vitest.CMD run` | **4 passed**（2 files） |
| API `/health` | HTTP GET | `{"status":"ok",...}` |
| API `/health/ready` | HTTP GET | `{"status":"ok","dependencies":{"postgresql":"ok","redis":"ok"}}` |
| Web 首页 | HTTP GET :3010 | HTTP 200 |
| 真实 PostgreSQL | `\dt` | 0 张业务表 |
| Compose 服务 | `docker ps` | 5 个 Construction 容器 Up，PG/Redis healthy |

**合计：28 个自动化用例全部通过。** 这与 `P0_A_TEST_EVIDENCE.md` 的记录一致。

### 8.2 测试覆盖的真实边界（FACT）

这 28 个用例覆盖的是：

- 配置解析、健康检查、错误响应、请求 ID。
- 本地存储 CRUD 与路径穿越。
- 真实 PG `SELECT version()` / Redis ping 往返。
- ARQ 入队、消费、失败可观测。
- 前端首页渲染与 API Client 错误解析。

**不覆盖**：任何业务规则、任何 RLS/权限、任何数据库表、任何迁移、任何并发、任何幂等、任何成本/库存逻辑。

### 8.3 P0-B 设计测试计划（DOC）

- `P0_B_DESIGN_REVIEW_TEST_PLAN.md` 共 **448 个唯一测试编号**（T-01 ~ T-448）。
- 文档明确声明：“本文件是测试计划，不是已执行测试的结果”；Round 15/16 新增用例全部 **NOT TESTED**。
- 其中包含大量必须在真实 PostgreSQL 双会话环境执行的并发/RLS/触发器用例（如 T-326、T-367、T-386、T-446/T-447）。
- 结论：**448 条测试 = 0 条执行。** 不能把测试计划写成测试通过。

### 8.4 CI（FACT + UNVERIFIED）

- `.github/workflows/backend.yml`、`frontend.yml` 已存在，配置了 PG/Redis service、Ruff、mypy、Alembic、pytest、ESLint、tsc、Vitest、Next build。
- 本次无法读取 GitHub Actions 运行记录（未认证/未提供运行日志），远程 CI 实际结果标记 **UNVERIFIED**。
- P0-A 报告中的“远程 CI UNKNOWN”至今没有被新的远程运行证据取代。

---

## 9. 项目成熟度评估

| 维度 | 状态 | 证据 | 说明 |
|---|---|---|---|
| 需求完整度 | **DESIGN COMPLETE** | 16 份基线文档 + PRD；15 个 OI、19 个 PD 仍开放 | 需求范围清楚，但关键业务口径未决 |
| 架构成熟度 | **DESIGN COMPLETE** | 02、03、ADR-001~012 | 模块化单体、依赖方向、Outbox 已定义；ADR 全部 Proposed |
| 数据库成熟度 | **IN PROGRESS** | 04/05 逻辑设计；0 ORM；0 迁移；0 真实表 | 设计体量大，但不可执行、未验证 |
| 权限成熟度 | **DESIGN COMPLETE** | 06：168 权限点、13 角色、RLS 设计 | 设计完整；0 行实现；0 条真实测试 |
| 业务成熟度 | **NOT STARTED** | `app/modules` 为空 | 19 项业务功能 0 实现 |
| 代码成熟度 | **IN PROGRESS** | 28 测试通过；约 1200 行骨架代码 | 基础设施可运行，无业务代码 |
| 测试成熟度 | **IN PROGRESS** | 28 个基础设施测试通过；448 条设计测试 0 执行 | 测试体系设计完整，执行证据集中在基础设施 |
| 安全成熟度 | **DESIGN COMPLETE** | 安全设计详尽；代码层仅日志脱敏/错误处理 | 设计层强，代码层弱，真实库零验证 |
| 部署成熟度 | **IN PROGRESS** | 本地 Compose 5 服务运行；无 Nginx/MinIO/staging/prod | 开发环境可跑，不具备生产部署条件 |
| 文档成熟度 | **IN PROGRESS** | 39 份 Markdown；存在过期状态与表述冲突 | 体量大、可追溯，但需一致性清理 |

**关于百分比的说明：** 本报告不使用“总体完成度百分比”。若必须量化，只能按可证据化的分母计算，例如：

- P0 Backlog 14 项：5 项 DONE（CORE-01/02/03/13/14）、1 项部分（CORE-12）、8 项 TODO → **P0 任务完成 5/14 ≈ 35.7%**（分母为 `14_IMPLEMENTATION_BACKLOG.md` P0 任务数）。
- 业务模块（P1-P4）任务：**0 项进入实现**。
- P0-B 设计测试 448 条：**0 条执行**。
- 数据库表：设计约 60+ 张，真实库 **0 张**。

这些比例只描述“任务/用例/表”的计数，不代表软件可用度。

---

## 10. 当前阶段判断（按模块）

| 模块/层面 | 所处阶段 | 判断依据 |
|---|---|---|
| 需求与总体架构 | **设计完成，待验收** | Stage 0 文档基线 + ADR（均 Proposed） |
| 工程基础设施（P0-A） | **已实现并测试** | 28 个测试通过、5 容器运行、健康检查真实 |
| P0-B 数据库/安全设计 | **设计修订中，未通过 Gate** | R16 状态 `DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW`；R15 独立审查曾判 `DESIGN_REVISION_INCOMPLETE` |
| 数据库实现（ORM/迁移/真实表） | **未开始** | 0 ORM、0 迁移、0 表 |
| 认证/RBAC/多租户 | **未开始** | 0 代码、0 真实测试 |
| 业务模块（进度/成本/采购/物料/后勤） | **未开始** | 0 业务代码 |
| 前端业务页面 | **未开始** | 仅首页与 2 个 UI 组件 |
| 测试与质量 | **基础设施级已建立；业务级未开始** | 448 条设计测试未执行 |
| 部署 | **本地开发环境可用；生产未准备** | 无 staging/生产/Nginx/备份演练 |

**总体结论：项目处于“基础设施已落地、核心设计基本完成但尚未通过设计门禁、业务实现为零”的阶段。**

对应任务书第十四节的选项：

> **B. 项目已基本完成设计，但尚未具备完整编码条件。**

更精确的拆分表述：

- P0-A 基础设施：**D（已进入实际程序开发，且该部分闭环）**。
- P0-B 数据/安全：**B（设计基本完成，编码条件不足）**。
- P1-P4 业务：**A（仍处于需求/设计阶段）**。

---

## 11. 当前程序究竟能做什么 / 不能做什么

### 能做（FACT）

1. 用 Docker Compose 启动 PostgreSQL 16、Redis 7、FastAPI、Next.js、ARQ Worker。
2. 访问 `/api/v1/health` 与 `/api/v1/health/ready`，真实反映 PG/Redis 可用性。
3. 通过统一 API Client 调用健康检查并解析错误结构。
4. 使用本地附件存储适配器进行受限路径的文件读写。
5. 向 ARQ 队列投递 `infra_ping`，由 Worker 消费并返回结果；`infra_failing` 可稳定失败并记录日志。
6. 运行 28 个自动化基础设施测试。
7. 运行 Alembic 空框架（`alembic heads/current` 成功，但无迁移）。

### 不能做（FACT）

1. 登录、注册、刷新 Token、邮箱验证码、Magic Link。
2. 创建公司、用户、角色、项目、项目成员。
3. 任何 RBAC 权限判定、任何租户/项目数据隔离。
4. 创建或查询任何业务表。
5. WBS、CPM、周计划、PPC、进度填报、资源需求。
6. 预算、清单、成本归集、冲正、EVM、月结。
7. 供应商、采购申请、询价、订单、收货、结算。
8. 物料、仓库、批次、库存流水、领料、调拨、损耗。
9. 机械台班、到货预约、营地、实名制、施工日志。
10. 审计日志、Outbox 事件、导入、通知、报表。
11. 数据库迁移、初始化数据、真实 RLS 策略、数据库角色。

---

## 12. 本次审计未完成/无法验证的事项

| 事项 | 状态 | 原因 |
|---|---|---|
| GitHub Actions 远程运行结果 | **UNVERIFIED** | 未提供远程运行日志/认证 |
| P0-B 设计在真实 PostgreSQL 的可执行性 | **NOT TESTED** | 仓库无完整 DDL、无迁移、无测试脚本 |
| 448 条 P0-B 测试 | **NOT TESTED** | 只有测试计划表，无自动化代码 |
| 真实并发/锁/触发器行为 | **NOT TESTED** | 未执行双会话 PG 测试 |
| 生产部署、备份恢复、性能 | **NOT TESTED / ENVIRONMENT UNAVAILABLE** | 无 staging/生产环境 |
| 前端 E2E（Playwright） | **NOT TESTED** | 仅有 Vitest 单测 |

---

## 13. 审计结论

1. **仓库有真实的工程基础，不是空仓库。** P0-A 的 FastAPI/Next.js/ARQ/PostgreSQL/Redis/Compose/CI 骨架已落地，28 个测试本次实测通过。
2. **仓库没有业务功能。** 0 ORM、0 迁移、0 业务表、0 业务 API、0 业务页面。
3. **设计文档体量大、迭代深，但仍处于“待验收”状态。** R3-R16 共 14 轮设计修订，（审计时点）R16 尚未推送、尚未通过负责人审查；448 条测试全部未执行。
4. **当前最准确的阶段判断是 B（设计基本完成但编码条件不足），叠加 P0-A 的 D（基础设施已实现）。**
5. **不能把“设计完成”描述为“程序功能完成”，也不能把“448 条测试计划”描述为“测试通过”。**

> 本报告所有结论均可由 Git SHA、文件路径、文本统计、真实容器/数据库/测试输出复核。未执行项已明确标注 `NOT TESTED` / `UNVERIFIED`。
