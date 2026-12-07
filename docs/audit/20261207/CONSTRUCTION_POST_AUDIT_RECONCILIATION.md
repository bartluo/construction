# Construction 全量审计发布后校准报告

**任务编号：** CONSTRUCTION-AUDIT-RECON-001  
**校准日期：** 2026-12-07  
**校准对象：** `docs/audit/20261207/` 六份审计报告  
**执行模式：** 审计报告校准；未修改业务代码、数据库设计原文、ORM、迁移或 API

> **后续状态说明（2026-12-07）：** 本报告是发布后校准的历史快照（基线 `f1d040d`），保留原状。技术负责人已随后在唯一主决策文件 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 第 4 节对 PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`：库存表项目级 RLS），项目负责人签署待定，PD-15 非 CLOSED；本报告中“PD-15 未决策/未决”为当时状态，当前状态以主决策文件与 2026-12-07 同步后的审计文档为准。

---

## CURRENT BASELINE UPDATE / 最终基线（2026-12-07）

**本轮修复前远程 main：** `f1d040d905d46064b07520f505c6667c45c695d7`（父 `f22f832`；38 / 134；Markdown 49、Python 31、TS/TSX 15）。本轮最终修复提交见 `git log -1`。

| 项 | 值 |
|---|---|
| 上一轮决策包基线 | `f22f8329316c9ed73e90e382f3cd58d9da280410`（37 / 133） |
| 本轮修复前远程 main | `f1d040d905d46064b07520f505c6667c45c695d7`（38 / 134） |
| 时点链 | `10b0a83` → `0d7ba5d` → `82a4598` → `f22f832` → `f1d040d` → 本轮修复提交 |

> 本文件第 1、3 节记录的是 `0d7ba5d` 时点的校准事实；当前最新状态以本节为准。

---

## 1. Git 基线重新确认（FACT）

| 检查项 | 结果 |
|---|---|
| 首次发布后校准提交 HEAD | `0d7ba5d4982a48431ea98f333ac2eb342ed91b09`（该次校准的基线） |
| 首次发布后校准提交 `origin/main` | `0d7ba5d4982a48431ea98f333ac2eb342ed91b09` |
| 该时点 main 是否包含 `b998785` | **是**（`git merge-base --is-ancestor b998785 HEAD` 退出码 0） |
| R16 五个提交是否全部进入 main | **是** |
| 审计报告提交的父提交 | `0d7ba5d` 的直接父提交 = `b99878590b0aa2e6e241aaafb6014a1a7d649898` |
| 该时点提交总数 | **35** |
| 该时点受版本控制文件数 | **130** |
| 工作区 | **clean**（`git status --porcelain` 为空） |

### 1.1 提交链

```text
10b0a83  docs(p0-b): round15 record push evidence and remote head
   ↓
15cbfea  docs(p0-b): round16 security context authenticity and reversal closure
2e543a5  docs(p0-b): round16 record git evidence and final head
1ea31ce  docs(p0-b): round16 tighten context trust boundary and audit role
f9a0944  docs(p0-b): round16 clarify direct login role for context open
b998785  docs(p0-b): round16 finalize git evidence chain
   ↓
0d7ba5d  docs(audit): add full project status audit reports (2026-12-07)
```

**结论：** 原文“R16 未推送 / 本地领先远程 5 个提交”只适用于**审计执行时点**，不适用于当前基线。远程 main 已同时包含 R16 与审计报告。

---

## 2. 六份审计报告校准结果

| 报告 | 校准方式 | 关键新增内容 |
|---|---|---|
| `CONSTRUCTION_FULL_PROJECT_STATUS_AUDIT.md` | 新增 `POST-AUDIT UPDATE` 节 | 当时 HEAD/提交数/文件数；R16 已推送；P1-10/N-01 CLOSED，N-02 SUPERSEDED；P0-01 仍 OPEN |
| `CONSTRUCTION_DEVELOPMENT_HISTORY_REVIEW.md` | 新增 `POST-AUDIT UPDATE` 节 | 原历史保留；当时远程最终 HEAD 由 `10b0a83` 更新为 `0d7ba5d`；当时 35 提交/130 文件 |
| `CONSTRUCTION_OPEN_ISSUES_REGISTER.md` | 新增状态复核节 + 逐项改状态 | P1-10、P2-01 CLOSED；N-01 CLOSED；P2-03/N-02 SUPERSEDED；台账 OPEN 31 / CLOSED 2 / SUPERSEDED 1；BLOCKED 1；NOT TESTED 448；UNVERIFIED 2 |
| `CONSTRUCTION_ARCHITECTURE_AND_DOCUMENT_CONSISTENCY_AUDIT.md` | 新增 `POST-AUDIT UPDATE` 节 | 设计原文未改，D-01~D-16 仍有效；核心表范围统一为 9 张 |
| `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` | 新增校准节 + 修正实施范围 | B1-03 由“7/8 张”统一为“9 张”；补 `project_groups`；明确 9/5/3 分批 |
| `CONSTRUCTION_EXECUTIVE_SUMMARY.md` | 新增三时点对照 + 校准结果 | 审计时点 / 报告提交时点 / 当前状态分开；当前问题数量与范围更新 |

**历史保护：** 所有报告均保留原始审计时点描述，没有删除或篡改历史记录；校准内容统一标记为 `POST-AUDIT UPDATE`。

---

## 3. 问题状态复核

| 编号 | 原状态 | 当前状态 | 判断依据 |
|---|---|---|---|
| P0-01 设计门禁未关闭 | OPEN | **OPEN** | R16 已推送，但负责人尚未审查并给出 Design Gate 结论；不得宣布 PASS |
| P0-02 真实 PG 验证为零 | OPEN | **OPEN** | 真实库仍 0 张业务表；448 条测试 0 执行 |
| P0-03 无完整 DDL/迁移 | OPEN | **OPEN** | 0 ORM、0 迁移；04 仅 9 个 `CREATE TABLE` 示例 |
| P0-04 上下文实施前置未满足 | OPEN / BLOCKED | **OPEN / BLOCKED** | `pgcrypto`、引导密钥、secret manager、TLS、日志策略未落地 |
| P0-05 PD-15 未决 | OPEN | **OPEN** | 库存表 RLS 范围仍待负责人决策 |
| P1-10 本地 5 提交未推送 | OPEN | **CLOSED** | 当时远程 main = 本地 HEAD = `0d7ba5d` |
| P1-09 远程 CI 无证据 | OPEN | **OPEN / NOT RUN** | `gh run list -R bartluo/construction -L 10` 返回 `[]`，无任何运行记录 |
| P2-01 README 状态过期 | OPEN | **CLOSED** | `README.md` 首段与 §9 已更新 |
| P2-03 R16 报告未记录最终 HEAD | OPEN | **SUPERSEDED** | 本报告记录 `b998785` 与 `0d7ba5d`；与 N-02 合并 |
| N-01 本地领先远程 5 个提交 | OPEN | **CLOSED** | `git rev-list --left-right --count origin/main...HEAD` = `0 0` |
| N-02 R16 最终 HEAD 未记录 | OPEN | **SUPERSEDED** | 与 P2-03 合并；R16 设计原文不改 |

### 3.1 当前数量

| 分类 | 数量 |
|---|---:|
| P0 OPEN | 5 |
| P1 OPEN | 11 |
| P1 CLOSED | 1（P1-10） |
| P2 OPEN | 11 |
| P2 CLOSED | 1（P2-01） |
| P2 SUPERSEDED | 1（P2-03） |
| P3 OPEN | 4 |
| **台账合计** | **34（OPEN 31 / CLOSED 2 / SUPERSEDED 1）** |
| 补充项 N-01 | CLOSED（不计入 34 项台账） |
| 补充项 N-02 | SUPERSEDED（与 P2-03 合并，不计入 34 项台账） |
| BLOCKED | 1（P0-04） |
| NOT TESTED | 448（P0-B 设计测试） |
| UNVERIFIED | 2（远程 CI；真实 PG 行为） |

---

## 4. 核心数据库实施范围不一致的解决

### 4.1 发现的不一致

| 位置 | 原文 | 问题 |
|---|---|---|
| `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` B1-03 标题 | “核心 7 张表” | 与正文清单不一致 |
| 同节正文 | 列出 8 张表 | 漏 `project_groups`，且顺序把 `user_roles` 放在 `projects` 之前 |
| `CONSTRUCTION_OPEN_ISSUES_REGISTER.md` P0-02 验收 | 7 张表（含 audit/outbox） | 与 B1-03 的 8 张不一致，且混入第二批表 |
| 同文 B1 交付物 | “核心 8 表” | 与标题 7 不一致 |

### 4.2 核对结论

依据 `14_IMPLEMENTATION_BACKLOG.md`（CORE-04 六表 + CORE-06 三表）、`04_DATABASE_DESIGN.md` FK-01~FK-10、`05_DATA_DICTIONARY.md` §3.2~§3.6.1：

- **第一批必须是 9 张身份与组织核心表**，不是 7 张或 8 张。
- `project_groups` **不能省略**：`projects.group_id` 的复合外键 FK-01 以 `project_groups (tenant_id, id)` 为目标键；省略会导致 `projects` 无法按设计建表。
- `user_roles` **必须最后建**：它依赖 `users`、`roles`、`projects` 与 `project_teams` 的有效任职触发器。
- 审计/事件/编号/幂等 5 张表属于第二批；附件/导入 3 张表属于第三批。
- P0-B 业务表总计 **17 张**：9 + 5 + 3。

**统一后的范围与逐表矩阵见：** `P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md`。

---

## 5. 测试证据校准

| 证据类型 | 数量/状态 | 可追溯性 |
|---|---|---|
| 历史 P0-A 测试证据 | 28 个（21 后端 + 3 Worker + 4 前端） | `P0_A_TEST_EVIDENCE.md`；执行日期 2026-12-05；Git SHA 未在证据文件中逐条记录 → **UNVERIFIED（SHA 绑定）** |
| 本次审计重新执行 | 28 passed（0 failed / 0 skipped） | 本次执行命令：`apps/api/.venv\Scripts\python.exe -m pytest -q`（21）、Worker 同命令（3）、`apps/web\node_modules\.bin\vitest.CMD run`（4）；执行日期 2026-12-07；工作副本 `b998785`；原始终端输出未作为文件留档 → **可复核，但日志未归档** |
| P0-B 448 条设计测试 | 448 个唯一 T 编号，全部 `NOT TESTED` | `P0_B_DESIGN_REVIEW_TEST_PLAN.md` |
| 真实 PostgreSQL 测试 | **0 执行** | 真实库 0 张业务表；无迁移脚本 |
| 远程 GitHub Actions | **0 次运行** | `gh run list -R bartluo/construction -L 10` 返回 `[]` |

**结论：**

- 不能把“本地 28 个测试通过”写成“远程 CI 通过”。
- 不能把“448 条测试计划”写成“测试通过”。
- 本次重新执行的 28 个测试可按上述命令复现，但没有独立日志文件归档，后续应在 CI 中固化。

---

## 6. README 状态更新

`README.md` 已更新：

- 首段不再写“当前处于 P0-A 工程基线阶段”，改为“P0-A 已完成 / P0-B 设计完成待审查 / 业务未开始”。
- 新增 §9 五段式状态：已完成基础设施、已完成设计、尚未通过、尚未开始、下一阶段目标。
- 明确“设计完成 ≠ 功能完成”“448 条测试计划 ≠ 测试通过”“本地测试 ≠ 远程 CI 通过”。

---

## 7. 下一阶段入口条件复核

| 条件 | 当前 | 结论 |
|---|---|---|
| R16 是否进入远程基线 | 是（`0d7ba5d` 父提交 `b998785`） | 已满足 |
| R16 是否经负责人审查 | 否 | **未满足** |
| Design Gate 是否通过 | `PENDING_OWNER_REVIEW` | **未 PASS** |
| `pgcrypto` 是否具备 | 未验证；真实 PG 未创建扩展 | **未满足** |
| 引导密钥/secret manager 方案 | 文档要求，无执行方案 | **未满足** |
| TLS / SQL 参数日志策略 | 文档要求，无环境证据 | **未满足** |
| PD-15 是否决策 | 不适用于 B1；仅库存/调拨实施前需要 | **不阻断 B1** |
| 第一批表范围是否冻结 | 本报告冻结为 9 张（待负责人确认） | **待确认** |
| 真实 PG 测试环境是否就绪 | 本地容器可用；无专用测试库/基线 | **部分满足** |

### 7.1 当前允许的审计/准备工作（不构成实施授权）

- 负责人审查 R16 并给出 Design Gate 结论。
- 起草 `pgcrypto`/secret/TLS/日志策略方案（不得执行数据库角色创建或建表）。
- 起草真实 PG 测试库与数据库角色方案（不得执行 DDL）。
- 评审并确认 `P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md`。

### 7.2 尚不能启动的工作

- P0-B 业务表 DDL/ORM/Alembic 迁移。
- 认证、RBAC、项目/成员、审计、Outbox 实现。
- P1-P4 任何业务开发。
- 生产部署。

### 7.3 阻断事项

- **P0-01**：Design Gate 未 PASS。
- **P0-04**：上下文实施前置未满足，P0-B 安全实施 BLOCKED。
- **P0-05**：PD-15 未决策；阻断 P3 库存/调拨，**不阻断 B1 第一批 9 表**。
- **P0-02/P0-03**：真实 PG 零验证、无完整 DDL/迁移。

### 7.4 需要负责人作出的决定

1. R16 Design Gate：PASS / HOLD（不得默认 PASS）。
2. 第一批 9 张表范围是否批准（含 `project_groups`）。
3. `user_roles.supplier_id`：P0 建可空列无 FK，还是暂不建列。
4. PD-15：库存表是否启用项目级 RLS。
5. 真实 PG 测试库方案与执行负责人。
6. 是否授权后续提交 P0-B 迁移（本轮不授权）。

---

## 8. 执行边界遵守情况

| 约束 | 是否遵守 | 说明 |
|---|---|---|
| 读取仓库/提交历史 | 是 | `git log/rev-list/merge-base/ls-files` |
| 修改本次审计报告 | 是 | 六份报告新增 `POST-AUDIT UPDATE` 与状态 |
| 新增审计范围矩阵 | 是 | `P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md` |
| 修改业务源代码 | 否 | 未触碰 `apps/` |
| 修改数据库设计原文 | 否 | 04/05/06/08/14 未改 |
| 新建 ORM/迁移 | 否 | `alembic/versions/` 未变 |
| 修改 API/业务逻辑 | 否 | 未触碰 |
| 创建数据库表 / DDL/DML | 否 | 仅只读查询 |
| 开始 P0-B/P1-P4 | 否 | 未开始 |
| 宣布 Design Gate PASS | 否 | P0-01 保持 OPEN |

---

## 9. 本轮执行结果

1. **修改前 HEAD：** `0d7ba5d4982a48431ea98f333ac2eb342ed91b09`。
2. **修改后 HEAD：** 本轮提交后由 `git rev-parse HEAD` 记录（见提交说明；报告落库后 HEAD 再前进 1 个提交）。
3. **修改文件清单：**
   - 六份 `docs/audit/20261207/CONSTRUCTION_*.md`（校准）。
   - 新增 `docs/audit/20261207/CONSTRUCTION_POST_AUDIT_RECONCILIATION.md`。
   - 新增 `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md`。
   - `README.md`（状态段与 §9）。
4. **CLOSED 问题数量：** 台账内 2（P1-10、P2-01）；SUPERSEDED 1（P2-03）；补充项 N-01 亦 CLOSED，N-02 与 P2-03 合并。
5. **OPEN 问题数量：** 31（P0=5、P1=11、P2=11、P3=4）。
6. **BLOCKED 项目：** P0-04（R16 上下文实施前置）。
7. **核心数据库表最终建议范围：** 第一批 9 张身份与组织表；第二批 5 张审计/事件/编号/幂等表；第三批 3 张附件/导入表；P0-B 合计 17 张。
8. **是否仍有 Design Gate 阻断：** **是**。R16 已推送，但负责人审查与 Gate 结论未完成。
9. **是否修改任何程序代码：** **否**。仅修改审计报告、新增审计矩阵、更新 README 状态说明。
10. **远程 CI：** 0 次运行，仍为 UNVERIFIED / NOT RUN。

---

## 10. 结论

本轮只解决“发布后状态校准”和“实施范围口径不一致”，不构成开发授权。当前项目仍处于 **B（设计基本完成、编码条件不足）**：

- R16 已可远程审查，但 Design Gate 未 PASS。
- 首批数据库范围已从“7/8 张不一致”统一为 **9 张身份与组织核心表**。
- 真实 PostgreSQL 仍 0 张业务表，448 条测试仍 0 执行。
- P0-B 实施在 P0-01/P0-04/P0-05 关闭前不得启动。
