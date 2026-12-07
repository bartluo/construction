# Construction G0 正式决策审议包编制报告（001）

**任务编号：** G0-DECISION-REVIEW-001-R1
**报告日期：** 2026-12-07
**修订轮次：** R1（定点修订）
**对应主文件：** `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md`
**性质：** 编制与证据核对报告；不是批准记录，不是实施授权

> **后续状态更新（2026-12-07，任务 G0-OWNER-TECHNICAL-DECISIONS-001）：** 本报告记录的是 R1 定点修订轮次，保留历史。技术负责人已于 2026-12-07 在唯一主决策文件 `CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 中对 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`）；项目负责人签署仍待定，SCOPE/PD-15 均未 CLOSED，GD-06 为 DEFER，GD-07 维持 HOLD，B1/B2/B3 仍为 NOT AUTHORIZED。本报告第 3、6 节所列“仍为 OPEN”的状态描述不再代表当前技术决定状态，以主文件与 2026-12-07 同步后的审计文档为准。

---

## 1. 本轮基线

| 项目 | 结果 |
|---|---|
| 分支 | `main` |
| 当前 HEAD SHA | `97866a4bea0967ba74c02b55511c37c3bda66289` |
| HEAD 提交信息 | `docs(decision): add g0 formal owner decision review package` |
| HEAD 父提交 | `7781078baea4b71efdd72eab04c3a72b9f0a6d2c` |
| 远程 `origin/main` | `97866a4bea0967ba74c02b55511c37c3bda66289`（与本地同步，`0 0`） |
| 工作区状态 | clean |
| 任务开始时间 | 2026-12-07 21:09:58 +08:00 |
| 本轮提交 SHA | 以包含本报告与主文件的最终提交为准（见交付说明；不在文件内写入自身尚未产生的 SHA） |

---

## 2. 本轮修改文件

| 文件 | 类型 | 用途 |
|---|---|---|
| `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` | 修改（原新增于 `97866a4`） | 定点修订 R1-01（GD-05/GD-07 Gate 边界与证据边界）、R1-02（SCOPE-OPEN-03 复合外键删除语义） |
| `docs/decision/20261207/CONSTRUCTION_G0_DECISION_PACKAGE_COMPILATION_REPORT_001.md` | 修改（原新增于 `97866a4`） | 定点修订 R1-03（检查状态改为实际执行记录） |

**新增文件：** 无。
**删除文件：** 无。
**未修改：** 任何源代码、ORM、Alembic 迁移、数据库对象、RLS、Docker/生产配置、审计/设计源文件、README。

---

## 3. 证据核对结果

| 核对项 | 实际结果 | 核对方式 |
|---|---|---|
| 8 份指定源文件 | 均存在并已实际读取 | Read + `git log -1 -- <file>` |
| 452 条测试编号 | 唯一编号 452 个（T-001~T-452） | 对测试计划做编号去重统计 |
| 测试执行状态 | 0 执行、0 通过、0 失败、0 跳过、452 NOT TESTED | 测试计划末尾统计；本轮未执行测试 |
| 真实 PostgreSQL 业务表 | 0 张 | `docker exec ... information_schema.tables`（public BASE TABLE） |
| 数据库角色 | 无 `cp_%` 角色 | 只读查询 `pg_roles` |
| Alembic 业务迁移 | 0 个（`versions/` 仅 `.gitkeep`） | 目录检查 |
| 业务 ORM | 0 个（`modules/` 仅 `__init__.py`） | 目录检查 |
| GitHub Actions | 0 次运行（`[]`） | `gh run list -R bartluo/construction -L 10 --json ...`（账号 `bartluo` 已登录） |
| Design Gate / G0 | HOLD | 决策包、下一阶段建议、开放问题台账、README 一致 |
| B1 / B2 / B3 | 全部 NOT AUTHORIZED | 同上 |
| AUDIT-D1 | APPROVED（方案 A） | `CP_AUDIT_ROLE_ACCESS_DECISION.md`、`CONSTRUCTION_OWNER_DECISION_AUDIT_001.md` |
| AUDIT-D4 | IMPLEMENTATION BLOCKED | 同上 |
| 方案 B | NOT APPROVED / DEFERRED | 同上 |
| PD-06/11/12/13/14/16/17/18/19 | 全部 OPEN | `P0_B_OPEN_DECISIONS.md` |
| PD-15 | **OPEN（R1 时点历史记录）**；不阻断第一批 9 表 | `P0_B_OPEN_DECISIONS.md`、开放问题台账 P0-05 |

---

## 4. 主文件结构核对

- [x] 文件控制信息，状态为 `DRAFT — PENDING OWNER REVIEW`
- [x] 项目当前真实状态表
- [x] GD-01~GD-07 独立成节（7/7）
- [x] 每个 GD 项包含：编号、主题、当前问题、相关文件与证据、可选方案、技术影响、建议、建议理由、不采纳后果、负责人决定、决定理由、决定日期、签署状态
- [x] SCOPE-OPEN-01~05 独立成节（5/5），包含 OPEN 原因、设计影响、建议、可选方案、决策栏、是否阻塞 B1、是否阻塞后续阶段、所需证据
- [x] PD-15 独立成节，明确不阻断第一批 9 表、阻断后续库存实施、不得标记 CLOSED
- [x] 历史决策与约束：AUDIT-D1、`cp_audit_ro` 无 BYPASSRLS、未来必须 NOBYPASSRLS、方案 B 未批准、AUDIT-D4 BLOCKED、PD 与 OI 状态
- [x] 逐项签署汇总表（7 + 5 + 1 = 13 项）
- [x] 状态转换规则（11 条）
- [x] 质量自检清单（14 项）
- [x] 边界声明与待独立复核事项

---

## 5. 本轮检查（实际执行记录）

> 本节只记录本轮实际执行的检查。未执行项明确标注 `NOT RUN`；不以“预期通过”作为结果，不以静态审查代替真实 PostgreSQL 执行。

### 5.1 已执行检查

| 检查项 | 实际执行命令（PowerShell 5） | 实际结果 |
|---|---|---|
| 决策编号完整性 | `Select-String` 统计主文件 `^### GD-0[1-7]：`、`^### 3\.[1-5] SCOPE-OPEN-0[1-5]`、`^## 4\. PD-15` | 通过：GD=7、SCOPE=5、PD-15=1 |
| 文件引用有效性 | 正则提取主文件反引号内 `docs/...` 与 `README.md` 路径，逐项 `Test-Path` | 通过：refs=14、missing=0 |
| Markdown 表格结构 | 遍历两份文档的连续表格行，比对每行分隔符数量与表头一致，并校验分隔行 | 通过：files=2、tables=35、mismatches=0 |
| Markdown 标题结构 | 统计 `^# ` 并校验无 `^#+[^# ]` 畸形标题 | 通过：h1=2、malformed=0 |
| 空白/冲突标记 | `git diff --check` | 通过：exit 0，无输出 |
| 变更范围 | `git diff --stat` | 2 个文件发生变更（仅两份正式审议文档） |
| 452 条测试编号与状态 | 正则提取测试计划 `T-\d{2,3}` 去重；读取末尾统计声明 | 通过：unique=452、min=1、max=452；声明为 0 执行、452 NOT TESTED |
| 修订后关键状态 | `Select-String` 检索主文件 | 通过：Design Gate HOLD、B1/B2/B3 NOT AUTHORIZED、SCOPE-OPEN-03 保持 OPEN、负责人签署栏留空 |

### 5.2 未执行项（NOT RUN）

| 检查项 | 状态 | 原因 |
|---|---|---|
| 真实 PostgreSQL 16 测试执行 | **NOT RUN** | 本轮无数据库实施授权，未执行任何 DDL/DML 或测试 |
| GitHub Actions 远程运行 | **NOT RUN（本轮未触发）** | 本轮仅文档修订；历史查询仍为 0 次运行 |
| 项目负责人签署验证 | **NOT RUN** | 签署栏保持空白，不代替负责人签署 |

**说明：** 上表“实际结果”来自本轮命令输出；`git diff --check` 的 exit 0 与无输出为实际结果，不是预期值。

---

## 6. 历史快照：原审议包编制时尚未解决的问题

1. 全部 GD-01~GD-07 仍待项目负责人逐项决定与签署。
2. 全部 SCOPE-OPEN-01~05 仍为 OPEN。
3. PD-15 仍为 OPEN；PD-06/11/12/13/14/16/17/18/19 及 PD-01~05/07~10 仍为 OPEN。
4. OI-01~OI-15 仍为 OPEN。
5. Design Gate / G0 仍为 HOLD；B1/B2/B3 仍为 NOT AUTHORIZED。
6. 真实 PostgreSQL 验证仍为 0；452 条测试仍为 0 执行、452 NOT TESTED；GitHub Actions 仍为 0 次运行。
7. 独立技术负责人复核尚未执行；本轮不代替复核结论。

---

## 7. 交付与停止

- 本轮仅修改 2 份正式审议文档，未新增或删除文件，未修改源代码、ORM、迁移、数据库对象、角色、RLS、Docker/生产配置。
- 主文件与本报告提交并推送至 `origin/main` 后应立即停止，等待独立技术负责人读取远程仓库并给出复核结论。
- 不得自行进入下一阶段；不得要求项目负责人在独立复核前提前签署。
