# Construction 项目遗留问题与风险台账

**审计任务编号：** CONSTRUCTION-FULL-AUDIT-001  
**审计日期：** 2026-12-07  
**基线：** 本地 `b998785` / 远程 `10b0a83`  
**分级定义：**

- **P0 阻断**：不解决不能安全进入下一阶段（P0-B 实施）。
- **P1 高风险**：可能导致数据错误、权限漏洞、业务逻辑错误或架构返工。
- **P2 一般**：不影响当前核心流程，但需在后续阶段解决。
- **P3 优化**：性能、体验、维护性、文档一致性。

**统计：** P0 = 5，P1 = 12，P2 = 13，P3 = 4，合计 34 项。  
**已解决（设计层）= 20 组**；**真实数据库验证通过 = 0 项**。

---

## 一、P0 阻断性问题（5 项）

### P0-01 设计门禁未关闭

| 字段 | 内容 |
|---|---|
| 问题描述 | R16 状态为 `DESIGN_REVISION_COMPLETE_PENDING_OWNER_REVIEW`；R15 独立审查曾判定 `DESIGN_REVISION_INCOMPLETE`；R16 的 5 个提交未推送远程，负责人无法在远程基线审查最新设计。 |
| 发现依据 | `P0_B_DESIGN_REVIEW_REVISION_REPORT.md:1832-2073`（R16-9）；`git log origin/main..HEAD`（5 个未推送提交） |
| 涉及文件 | `docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md`、`P0_B_OPEN_DECISIONS.md`、`P0_B_DESIGN_CONSISTENCY_MATRIX.md` |
| 影响模块 | 全项目 |
| 风险等级 | P0 |
| 是否阻断后续 | **是** |
| 解决建议 | 1) 负责人审查 R16；2) 通过后 push 到 `origin/main`；3) 明确 Design Gate 结论（PASS/HOLD）；4) 未通过前不得开始 P0-B 编码。 |
| 前置依赖 | 无 |
| 验收标准 | 远程 main 包含 R16 全部修订；负责人书面确认 Design Gate 结论；工作区 clean。 |

### P0-02 真实 PostgreSQL 验证为零

| 字段 | 内容 |
|---|---|
| 问题描述 | P0-B 448 条测试全部 `NOT TESTED`；58 条复合外键 0 条创建；RLS 策略、触发器、函数 0 条在真实 PG 执行；真实库 0 张业务表。 |
| 发现依据 | `P0_B_DESIGN_REVIEW_TEST_PLAN.md`（448 个 T 编号，Round 15/16 全标 NOT TESTED）；`docker exec ... \dt` → 0 表；`alembic/versions/` 仅 `.gitkeep` |
| 涉及文件 | `docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`、`04_DATABASE_DESIGN.md`、`alembic/env.py` |
| 影响模块 | 数据库、安全、成本、库存、调拨、Outbox |
| 风险等级 | P0 |
| 是否阻断后续 | **是** |
| 解决建议 | 建立真实 PostgreSQL 16 测试基线：创建数据库角色、安全 schema、首批表与 RLS；按 T-01~T-30 先跑通隔离与复合 FK；再逐步扩展。 |
| 前置依赖 | P0-03（可执行 DDL）、P0-04（上下文方案） |
| 验收标准 | 至少 P0 核心表（companies/users/roles/projects/project_teams/audit_logs/outbox_events）在真实 PG 建表成功；RLS 越权用例真实通过；有可追溯测试输出。 |

### P0-03 无完整可执行 DDL / Alembic 迁移

| 字段 | 内容 |
|---|---|
| 问题描述 | 04 文档 234 KB、57 个实体小节，但只有 9 个 `CREATE TABLE` 示例；没有完整建表 DDL；`target_metadata = None`；0 个迁移脚本。 |
| 发现依据 | 对 `04_DATABASE_DESIGN.md` 文本统计：`CREATE TABLE`=9、`CREATE POLICY`=15、`CREATE TRIGGER`=18、`CREATE FUNCTION`=29；`apps/api/alembic/env.py:22`；`alembic/versions/` |
| 涉及文件 | `04_DATABASE_DESIGN.md`、`05_DATA_DICTIONARY.md`、`apps/api/alembic/env.py` |
| 影响模块 | 全部业务模块 |
| 风险等级 | P0 |
| 是否阻断后续 | **是** |
| 解决建议 | 按 14 Backlog 的 P0-CORE-04/06/07/08 顺序，把设计转换为 ORM + Alembic 迁移；先做核心 7 张表，再逐域扩展；每个迁移必须可 up/down。 |
| 前置依赖 | P0-01 设计门禁通过 |
| 验收标准 | `alembic upgrade head` 在空库成功；`alembic downgrade base` 成功；表/约束/索引数量与 04/05 一致；迁移脚本进入 CI。 |

### P0-04 可信上下文方案实施前置未满足

| 字段 | 内容 |
|---|---|
| 问题描述 | R16 上下文真实性依赖 `pgcrypto`（`security.digest`）、仅服务端持有的引导密钥、secret manager 注入/轮换、TLS、关闭 SQL 参数日志、连接池重置。这些前置在仓库中均未落地。 |
| 发现依据 | `P0_B_DESIGN_REVIEW_REVISION_REPORT.md:1854-1890`（R16-1.2~1.4）；`P0_B_OPEN_DECISIONS.md:44-45`（实施前置 BLOCKED） |
| 涉及文件 | `04_DATABASE_DESIGN.md` §5.3、`P0_B_OPEN_DECISIONS.md` |
| 影响模块 | 安全、认证、所有 RLS |
| 风险等级 | P0 |
| 是否阻断后续 | **是** |
| 解决建议 | 在实施前完成：1) 确认 PG 可用 `pgcrypto` 并固定 schema；2) 设计引导密钥注入/轮换方案；3) 关闭 SQL 参数日志；4) 确认连接池模式；5) 编写 `fn_context_open` 的失败关闭测试。 |
| 前置依赖 | 无（可与 P0-01 并行） |
| 验收标准 | 前置清单逐项有环境证据；缺任一项时 P0-B 实施状态标记 BLOCKED，不得退回 GUC 信任。 |

### P0-05 PD-15：库存表是否启用项目级 RLS 未决

| 字段 | 内容 |
|---|---|
| 问题描述 | `stock_moves` / `stock_batches` 是否在 P0-B 实施期启用项目级 RLS 未决；若不启用，同租户跨项目缺少数据库第二道防线；若启用但触发器不改 SECURITY DEFINER，跨项目调拨会被误拒。 |
| 发现依据 | `P0_B_OPEN_DECISIONS.md:22`（PD-15，OPEN） |
| 涉及文件 | `P0_B_OPEN_DECISIONS.md`、`04_DATABASE_DESIGN.md` §6.6.4 |
| 影响模块 | 库存、调拨、安全 |
| 风险等级 | P0 |
| 是否阻断后续 | **是（阻断 P0-CORE-08 冻结）** |
| 解决建议 | 在 P0-B 实施前由负责人决策；若启用，按 PD-15 建议把三个不变量函数改为受控 SECURITY DEFINER（固定 search_path、REVOKE PUBLIC、仅结构化校验）。 |
| 前置依赖 | P0-01 |
| 验收标准 | 决策记录写入 `P0_B_OPEN_DECISIONS.md`；对应 RLS/触发器 SQL 与测试用例更新；真实 PG 验证跨项目调拨与同租户隔离。 |

---

## 二、P1 高风险问题（12 项）

| ID | 问题 | 依据 | 影响 | 解决建议 | 验收标准 |
|---|---|---|---|---|---|
| P1-01 | 业务 ORM 与模块为空 | `apps/api/app/modules/__init__.py` 仅说明文字 | 无任何业务能力 | 按 P0-CORE-04 起建 models/services/routers | 首个核心模块可 CRUD，有测试 |
| P1-02 | 认证/JWT/Refresh/验证码未实现 | 无 auth 代码；14 P0-CORE-05 TODO | 无法登录 | 实现 token 生命周期、限流、登出 | 登录/刷新/过期/撤销测试通过 |
| P1-03 | RBAC 未实现，168 权限点未入库 | 06 有矩阵；无 permissions 表/中间件 | 无法授权 | 建权限点种子数据 + 授权检查 | 12 类角色越权测试真实通过 |
| P1-04 | RLS 与数据库角色未创建 | 04 §5 设计；真实库无角色/策略 | 租户/项目隔离为零 | 建 cp_app/cp_worker/cp_admin/cp_migration + FORCE RLS | 真实 PG 隔离测试通过 |
| P1-05 | 不可变事实权限/触发器未实现 | 04 §5.1.1/§5.1.2 设计；无表/触发器 | 成本/库存可被改写 | 建表时同步 REVOKE UPDATE/DELETE + 触发器 | UPDATE/DELETE 被真实拒绝 |
| P1-06 | 调拨三表复杂逻辑未验证 | R11-R16 反复修订；T-329~T-403 NOT TESTED | 跨项目越权/库存不一致 | 先跑 U1-U6 判定矩阵与 out/in 配对测试 | 全部关键用例真实 PG 通过 |
| P1-07 | ActualCost 四层/16 项幂等未验证 | R16-B01/B02/B03；T-404~T-448 NOT TESTED | 重复记账/冲正不一致 | 实现四层闭合与延迟触发器 | 16 项幂等用例 + 并发用例通过 |
| P1-08 | 58 条 FK 未创建；U-01 索引未建 | 04 §6.5 静态清单；05 §10 | 跨租户/项目引用风险 | 迁移中逐条建复合 FK；先建目标唯一键 | 空库建表成功；跨租户插入被拒 |
| P1-09 | 远程 CI 运行无证据 | `.github/workflows/*.yml`；报告称 UNKNOWN | 质量门禁不可信 | 首次 push 后核对 Actions 结果 | 远程 CI 全绿截图/日志 |
| P1-10 | 本地 5 提交未推送，证据链分裂 | `origin/main..HEAD` = 5 | 审查/CI 基于旧基线 | 审查通过后 push | 远程 main = 本地 HEAD |
| P1-11 | 10+ 业务决策 OPEN | PD-06/11/12/13/14/15/16/17/18/19 | P2/P3 口径不确定 | 按最迟决策时间逐项确认 | 每项有决策记录或临时默认 |
| P1-12 | 448 条测试无自动化执行器/覆盖率 | 仅测试计划文档 | 无法回归 | 把测试计划转为 pytest 用例 | 核心用例进入 CI，覆盖率可测 |

---

## 三、P2 一般问题（13 项）

| ID | 问题 | 依据 | 建议 |
|---|---|---|---|
| P2-01 | README 仍写“P0-A 工程基线阶段”，未反映 P0-B 设计进展 | `README.md:3`、`:145-148` | 更新状态段落，区分“代码现状”与“设计现状” |
| P2-02 | 06 角色矩阵用 `core:user:*`、`progress:wbs:*` 等简写，与 §3.1“禁止通配符”表述冲突 | `06_RBAC_PERMISSION_MATRIX.md:66-73` vs `:186-197` | 明确“角色表简写仅为展示，入库必须展开为原子权限点” |
| P2-03 | R16 报告未记录最终 HEAD `b998785`（停在 `f9a0944` 之后） | `P0_B_DESIGN_REVIEW_REVISION_REPORT.md:2060-2065` | 补记最终 SHA，或声明“以 git rev-parse 为准” |
| P2-04 | 一致性矩阵标题仍为“Round 13 校准版”，但已含 R14-R16 | `P0_B_DESIGN_CONSISTENCY_MATRIX.md:1` | 改为“Round 16 校准版” |
| P2-05 | P0-A 报告内部“5 个提交”与“7 个提交”不一致 | `P0_A_IMPLEMENTATION_REPORT.md:19-27` vs `:132` | 更正 A01 描述 |
| P2-06 | `16_OPEN_ISSUES` OI-09 仍写“ARQ 还是 Celery”，但 ARQ 已实现；13 文档仍称 PG/Redis 状态 UNKNOWN | `16_OPEN_ISSUES.md:13`、`13_DEPLOYMENT_OPERATIONS.md:68-72` | 更新为已实现/已运行事实 |
| P2-07 | 12 份 ADR 全部 Proposed，但 ARQ、本地存储、模块化单体已在 P0-A 实施 | `docs/engineering/ADR/*` | 对已实施 ADR 标记 Accepted（或说明为何仍 Proposed） |
| P2-08 | 前端仅脚手架：首页 + 2 个 UI 组件 | `apps/web/src/**` | P1 前建立登录、项目切换、权限布局 |
| P2-09 | 存储仅本地适配器，MinIO 未实现 | `storage/local.py`、`STORAGE_BACKEND` 允许 minio | 生产前实现 MinIO 或明确只用本地卷 |
| P2-10 | Worker 仅 2 个基础设施任务，无 Outbox 消费者、无月结任务 | `apps/worker/app/tasks.py` | P0-CORE-09 实现 Outbox 消费骨架 |
| P2-11 | 无业务 OpenAPI schema | 仅健康检查路由 | 随核心模块补 OpenAPI 契约测试 |
| P2-12 | 无性能/并发基准 | 无 benchmark/并发 CI | P1 CPM、P2 月结、P3 库存并发前补基准 |
| P2-13 | 无依赖漏洞扫描/密钥扫描证据 | CI 未包含 audit/secret scan | 在 CI 增加 pip-audit/npm audit/gitleaks |

---

## 四、P3 优化问题（4 项）

| ID | 问题 | 建议 |
|---|---|---|
| P3-01 | 19 周单人估算未按实际进度校准 | P0-B 结束后重新估算，不对外承诺固定周期 |
| P3-02 | 文档中英文混排、提交信息风格不一 | 统一提交类型前缀（feat/fix/docs/chore）与术语表 |
| P3-03 | 本地存在 `.screenshots/`、`node_modules/`、缓存目录 | 确认均在 `.gitignore`；提交前 `git status` 检查 |
| P3-04 | 历史章节保留旧状态词（FIXED/PASS/未 push） | 以 R16 校准章节为准，历史不删除但需显式标注 |

---

## 五、已解决问题清单（设计层，20 组）

> 说明：以下“已解决”仅指**文档层已修订**，不等于真实数据库验证通过。

| 组 | 编号 | 主题 | 证据 |
|---|---|---|---|
| R3 | B01-B06、I01-I08 | 复合 FK、RLS、表分类、供应商、冲正、月结、权限原子化、通配符、任职历史、唯一键、仓库、数量口径、DAG | `P0_B_DESIGN_REVIEW_REVISION_REPORT.md:40-62` |
| R4 | B01、I01、I02、B05 | plant_hours FK、不可变事实权限、仓库归属、跨行冲正、36 FK | 同上 R4 章 |
| R5 | B01、I01、I02、B05 | 不可变事实矩阵、归属闭环、39 FK、ActualCost 字段 | R5 章 |
| R6 | B01、I01、I02、B05 | 事件字段保护、调拨重建、ActualCost 一致性、全量 FK | R6 章 |
| R7 | B01、I01、B05、I02 | 事件触发器、out/in 配对、多原事实冲正、FK | R7 章 |
| R8 | B01、I01、B05、I02 | 事件触发器闭环、调拨方案、ActualCost 统一、FK | R8 章 |
| R9 | B01、I01、B05、I02 | 事件状态机、调拨事务、冲正 FK、FK 审计 | R9 章 |
| R10 | I01-A/B/C、B05、B01 | 约束、RLS SQL、生命周期、FK、项目一致性、Worker 协议 | R10 章 |
| R11 | B01、I01、I02、B05、B06 | Outbox claim、调拨三表 RLS、pending 生命周期、四层闭合 | R11 章 |
| R12 | B01、I01、I02、B05 | 终态字段、transfer_id、cancelled 零流水、变量名/孤立 fact | R12 章 |
| R13 | B01、I01、B05 | Outbox 租约/授权、RLS 角色、ActualCost 对齐、58 FK | R13 章 |
| R14 | B01、I01、I02、B05 | clock_timestamp、RLS 递归、已执行冻结、九参数 | R14 章 |
| R15 | I01、I02、I03、B05 | 第三项目越权、DEFINER 探测、明细原子性、九参数读回 | R15 章 |
| R16 | I01、B01、B02、B03 | 上下文真实性、四层双向闭合、金额数量、16 项幂等 | R16 章 |

**注：** R14 的 4 条结论已被 R15 撤回，不计入“有效已解决”。

---

## 六、未解决问题清单

### 6.1 未实现（代码层）

- 全部业务模块（19 项功能）。
- 认证、RBAC、多租户上下文。
- ORM、迁移、业务表。
- Outbox 消费者、审计日志、导入、通知。
- 前端业务页面。
- 生产部署、备份、监控。

### 6.2 未验证（真实环境）

- 58 条复合外键。
- RLS 策略与数据库角色。
- 不可变事实触发器。
- 调拨三表状态机与延迟触发器。
- ActualCost 四层闭合与 16 项幂等。
- Outbox 租约/claim 并发。
- R16 上下文 token 失效/并发/连接池。
- 448 条 P0-B 测试。

### 6.3 未决策（业务）

- PD-01 库存计价。
- PD-02 价税口径。
- PD-03 税额舍入。
- PD-04 分包计量口径。
- PD-05 公共管理费分摊。
- PD-06 数量/金额分离冲正。
- PD-07 项目群职责。
- PD-08 电子发票。
- PD-09 移动端形态。
- PD-10 多币种。
- PD-11 跨项目调拨审批层级。
- PD-12 调拨价值/成本转移。
- PD-13 目标批次创建与成本继承。
- PD-14 同请求重复原事实。
- PD-15 库存表 RLS 范围。
- PD-16 单侧成员修改本端端点。
- PD-17 表头 executed 推进时机。
- PD-18 取消已回填 fact 的明细。
- PD-19 跨项目单侧执行。

**共 19 项，全部未关闭。** R16 只对 PD-06/11/12/13/14/15/16/17/18/19 明确“保持 OPEN”，PD-01~05/07~10 仍按原清单 OPEN。

### 6.4 本次新发现

| 编号 | 问题 | 等级 | 说明 |
|---|---|---|---|
| N-01 | 本地领先远程 5 个提交 | P1/P2 | R16 未推送，审查基线分裂 |
| N-02 | R16 报告未记录最终 HEAD `b998785` | P2 | 元数据滞后 |
| N-03 | 06 角色表通配符简写与无通配符规则冲突 | P2 | 需注明“展示简写” |
| N-04 | README 状态过期 | P2 | 仍写 P0-A |
| N-05 | 一致性矩阵标题过期 | P2 | 仍写 Round 13 |
| N-06 | P0_A 报告提交数自相矛盾 | P2 | 5 vs 7 |
| N-07 | ADR 全部 Proposed 但部分已实施 | P2 | ARQ、本地存储 |
| N-08 | 环境事实过期 | P2 | PG/Redis 已运行 |
| N-09 | `actual_costs` 复合 FK 目标唯一索引未建 | P1 | U-01 已知 |
| N-10 | 448 条测试无自动化执行器 | P1 | 计划≠测试 |

### 6.5 历史遗留

- R15 报告“未 push”与事实不符（已由 R16 更正，历史保留）。
- R11/R12“57 条 FK”错误（R13 更正为 58）。
- R14 四条错误结论（R15 撤回）。
- Stage 0 的 15 个 OI 仍全部开放。

### 6.6 暂时不需要解决（P3/延后）

- 多币种、汇率（PD-10，P5）。
- 电子发票税局对接（PD-08，P3 前）。
- 移动端 APP/小程序（PD-09，P5）。
- BIM/4D（P5）。
- 甘特组件最终选型（P1 第 1 周 spike）。
- 生产服务器/域名/备份盘（上线前）。

---

## 七、问题闭环总表

| 状态 | 数量 | 说明 |
|---|---:|---|
| 设计层已修复 | 14 轮、约 50+ 子项 | 见“已解决”表；全部 NOT TESTED |
| 真实环境已验证 | **0** | 无真实 PG 业务测试 |
| 代码层已解决 | 1（存储路径穿越/日志脱敏/健康检查等基础设施） | 28 个测试通过 |
| 未实现 | 19 项业务功能 + 认证/RBAC/DB | 0 代码 |
| 未验证 | 448 条测试、58 FK、全部 RLS/触发器 | 0 执行 |
| 未决策 | 19 项 PD + 15 项 OI | 全部 OPEN |

**结论：** 当前问题台账的最大特征不是“问题多”，而是“所有关键问题都停在设计层、没有进入真实验证”。在 P0-01~P0-05 关闭前，不应开始 P0-B 编码；在 P1-01~P1-12 收敛前，不应进入 P1 进度模块。
