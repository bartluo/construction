# Construction 提交后基线与 Design Gate 一致性修复记录

**任务编号：** CONSTRUCTION-DG-CONSISTENCY-002  
**日期：** 2026-12-07  
**上一轮任务（002）基线：** `f22f8329316c9ed73e90e382f3cd58d9da280410`
**本轮（FINAL-003）修复前远程 main：** `f1d040d905d46064b07520f505c6667c45c695d7`
**其直接父提交：** `82a4598d2bbe846c33ddaa745c4af5e89ab6eba8`
**性质：** 审计文档一致性修复；**不批准任何业务代码或数据库实施**

---

## 0. CURRENT BASELINE UPDATE（FINAL-003，2026-12-07）

**本轮修复前远程 main：** `f1d040d905d46064b07520f505c6667c45c695d7`（父 `f22f832`；38 提交 / 134 文件 / 49 Markdown / 31 Python / 15 TS+TSX）。本轮最终修复提交见 `git log -1`。

> 第 1 节记录的是任务 CONSTRUCTION-DG-CONSISTENCY-002 时点的基线（37 / 133），属于历史事实；当前基线以本节为准。

---

## 1. 远程基线核实（FACT，任务 002 时点）

| 检查项 | 结果 |
|---|---|
| 任务 002 开始时远程 `main` HEAD | `f22f8329316c9ed73e90e382f3cd58d9da280410` |
| 直接父提交 | `82a4598d2bbe846c33ddaa745c4af5e89ab6eba8` |
| 提交总数 | 37 |
| 受控文件数 | 133 |
| Markdown | 48 |
| Python | 31 |
| TypeScript/TSX | 15 |
| R16 是否仍在历史 | 是（`b998785` 为祖先，`git merge-base --is-ancestor` 退出码 0） |
| 决策包提交修改文件 | `README.md` + `docs/audit/20261207/` 下 9 个文档（含新增决策包与范围矩阵），共 10 个文件 |
| 远程 GitHub Actions | `gh run list -R bartluo/construction -L 10 --json ...` 返回 `[]`，**UNVERIFIED / NOT RUN** |
| 工作区 | clean |

**与任务书预期对比：** HEAD、37 提交、133 文件、48 Markdown、31 Python、15 TS/TSX 全部一致，无差异。

**时点链（全部保留）：**

```text
10b0a83  审计执行
   ↓
0d7ba5d  审计报告提交（父 b998785）
   ↓
82a4598  发布后校准提交
   ↓
f22f832  Design Gate 决策包提交（任务 002 基线）
   ↓
<本轮>   一致性修复提交（见 git log -1）
```

---

## 2. 发现的问题与修复记录

| # | 问题 | 原文位置 | 修复前 | 修复后 | 修复理由 | 涉及设计原文 | 影响实施授权 |
|---|---|---|---|---|---|---|---|
| C-01 | 基线仍写成 `82a4598` / 36 文件 | 10 份审计文档的 CURRENT/POST 节、README §9.6 | “当前远程 82a4598；36 提交、132 文件” | 上一轮任务 002 基线 `f22f832`；37 提交、133 文件；历史时点保留 | 防止把历史 HEAD 当当前 HEAD | 否 | 否 |
| C-02 | 把 HOLD 描述为“有条件通过” | 决策包 C-01 | “HOLD（有条件通过）：先批准 B1…” | “建议 HOLD：不开放任何实施；PASS 也需另签 B1 授权” | HOLD 不等于有条件通过，也不能先实施后补验证 | 否 | **是** |
| C-03 | PD-15 被写成 B1 前置 | 下一阶段建议 B1-04、进入条件；问题台账 P0-05 | “B1-04 依赖 PD-15 决策”；“P0-05 阻断 P0-B RLS” | PD-15 只阻断 P3 库存/调拨；不阻断 B1 第一批 9 表 | 统一技术边界，避免错误阻断 B1 | 否 | **是** |
| C-04 | Gate PASS 与实施授权混同 | 决策包、下一阶段建议、README、问题台账 | “PASS 后开始 B1”；“PASS/HOLD 且批准 B1” | Gate 结论与 B1 授权分开；PASS 不自动授权 B2/B3 | 防止用 Gate PASS 推导全面开发授权 | 否 | **是** |
| C-05 | B1/B2/B3 未明确标注未授权 | 决策包 D 节、下一阶段建议 | 仅写“本轮均不授权” | 新增授权矩阵：三阶段均 `NOT AUTHORIZED` | 让授权状态唯一、无歧义 | 否 | **是** |
| C-06 | B-01~B-11 无状态分类 | 决策包 B 节 | 仅“当前证据/需要确认” | 增加状态列：部分满足/未落地/未确认/需实施验证 | 区分“设计写明”与“已落地” | 否 | **是** |
| C-07 | README 当前状态停在 36/132 | README §9.6 | “当前 36 个提交、132 个文件” | 37 提交、133 文件；补充 Gate/授权/PD-15/CI | 让 README 与审计文档一致 | 否 | 否 |
| C-08 | 综合总结把 82a4598 当当前基线 | 执行总结时点表 | “当前最新 82a4598” | 增加 `f22f832` 时点；历史时点保留 | 区分四个时点 | 否 | 否 |
| C-09 | 远程 CI 状态不够明确 | 各报告 CI 段 | “UNVERIFIED/UNKNOWN”混用 | 统一为 `UNVERIFIED / NOT RUN`，注明 0 次运行 | 不得把本地测试写成 CI PASS | 否 | 否 |
| C-10 | 审计报告数量写 8 份 | 全量审计/架构审计 CURRENT 节 | “8 份审计报告” | “9 份审计文档（含决策包）” | 与实际文件数一致 | 否 | 否 |
| C-11 | P0-01 验收未要求独立授权 | 问题台账 P0-01 | 只要求 Gate 结论 | 增加“若进入实施，必须有独立 B1 实施授权记录” | 落实 Gate 与授权分离 | 否 | **是** |

**设计原文是否修改：** 否。`04_DATABASE_DESIGN.md`、`05_DATA_DICTIONARY.md`、`06_RBAC_PERMISSION_MATRIX.md`、`08_COST_AGGREGATION_RULES.md`、`14_IMPLEMENTATION_BACKLOG.md` 均未改动。若原文存在依赖冲突，只在本记录中登记，不擅自修改。

---

## 3. Design Gate 统一语义

| 状态/概念 | 统一含义 |
|---|---|
| `PENDING_OWNER_REVIEW` | 负责人尚未作出正式决定；不得默认 PASS |
| `HOLD` | 设计或前置未满足；不批准数据库/ORM/迁移/DDL/DML、B2/B3；必须先关闭阻断项；**不是“有条件通过”** |
| `PASS` | 必须由负责人书面确认，并注明范围（仅 B1 或明确列出的范围）；**不自动授权 B2/B3** |
| 实施授权 | 独立书面记录：允许目录、ORM/迁移、数据库角色、业务表、测试环境、验收标准、禁止范围 |

**当前结论：** Design Gate **未 PASS**；**没有 B1 实施授权**；**B1/B2/B3 均未授权**；只允许审计、复核与文档修正。

---

## 4. PD-15 与 B1 的统一边界

1. PD-15 涉及库存表项目级 RLS，库存属于 **P3**，不属于第一批 9 张核心表。
2. 第一批 9 张表的 RLS 独立设计、独立测试，不以 PD-15 为前置。
3. PD-15 **不无条件阻塞**第一批 9 张表及其 RLS。
4. 任何 `stock_moves`、`stock_batches`、库存调拨或不变量函数的实施之前，PD-15 必须完成正式决策。
5. B1 不创建库存表；PD-15 的决策不得自动扩展到其他业务域。
6. `04/05/14` 原文未修改；本记录仅统一审计文档口径。

---

## 5. B1 前置条件状态（B-01~B-11）

| 编号 | 前置 | 状态 |
|---|---|---|
| B-01 | PostgreSQL 16 | **部分满足**（本地 16.15；生产/测试未确认） |
| B-02 | `pgcrypto` | **未落地** |
| B-03 | 引导密钥来源 | **未确认** |
| B-04 | Secret Manager | **未落地** |
| B-05 | TLS | **未确认** |
| B-06 | SQL 参数日志 | **未确认** |
| B-07 | 连接池模式 | **未确认** |
| B-08 | 数据库角色 | **未落地** |
| B-09 | DEFINER 固定 search_path | **需实施验证** |
| B-10 | REVOKE PUBLIC | **需实施验证** |
| B-11 | fail-closed 策略 | **未确认** |

**结论：** 设计文档写明不等于已经落地；本地容器存在不等于生产/测试环境满足。P0-04 保持 `OPEN / BLOCKED`。

---

## 6. 阶段授权矩阵

| 阶段 | Design Gate | 实施授权 | 状态 |
|---|---|---|---|
| B1 数据库安全基础设施 + 第一批 9 表 | `PENDING_OWNER_REVIEW` | 未签发 | **NOT AUTHORIZED** |
| B2 P0 核心功能 | 未审议 | 未签发 | **NOT AUTHORIZED** |
| B3 P1 进度纵向切片 | 未审议 | 未签发 | **NOT AUTHORIZED** |

B1 开始条件：负责人书面 Gate 结论 + 独立 B1 实施授权 + B-02~B-08 确认；PD-15 不作为 B1 条件。

---

## 7. 提交前强制自检结果

| 检查项 | 命令 | 结果 |
|---|---|---|
| 任务 002 修复前 HEAD | `git rev-parse HEAD` | `f22f832`（任务 002 基线） |
| 直接父提交 | `git rev-parse HEAD^` | `82a4598` |
| 提交数 | `git rev-list --count HEAD` | 37 |
| 受控文件 | `git ls-files \| Measure-Object -Line` | 133 |
| Markdown | `git ls-files '*.md'` | 48 |
| Python | `git ls-files '*.py'` | 31 |
| TS/TSX | `git ls-files '*.ts' '*.tsx'` | 15 |
| R16 祖先 | `git merge-base --is-ancestor b998785 HEAD` | 退出码 0（是） |
| 远程 CI | `gh run list -R bartluo/construction -L 10 --json ...` | `[]` → `UNVERIFIED / NOT RUN` |
| 空白错误 | `git diff --check` | 无输出（通过） |
| 变更规模 | `git diff --stat` | 见本轮提交输出 |
| 变更清单 | `git status --short` | 仅 `README.md` 与 `docs/audit/20261207/` |
| 禁止文件 | `git diff --name-only -- apps 04_DATABASE_DESIGN.md 05_DATA_DICTIONARY.md 06_RBAC_PERMISSION_MATRIX.md 08_COST_AGGREGATION_RULES.md 14_IMPLEMENTATION_BACKLOG.md` | 空 |

> 注：上表 HEAD/提交数/文件数为**本任务修改前**基线；本轮修复提交后的新 HEAD 见 `git log -1`，只增加文档，不改变 Gate 结论。

---

## 8. 修改文件清单

- `README.md`
- `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md`
- `docs/audit/20261207/P0_B_CORE_DATABASE_IMPLEMENTATION_SCOPE_MATRIX.md`
- `docs/audit/20261207/CONSTRUCTION_POST_AUDIT_RECONCILIATION.md`
- `docs/audit/20261207/CONSTRUCTION_FULL_PROJECT_STATUS_AUDIT.md`
- `docs/audit/20261207/CONSTRUCTION_DEVELOPMENT_HISTORY_REVIEW.md`
- `docs/audit/20261207/CONSTRUCTION_OPEN_ISSUES_REGISTER.md`
- `docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md`
- `docs/audit/20261207/CONSTRUCTION_ARCHITECTURE_AND_DOCUMENT_CONSISTENCY_AUDIT.md`
- `docs/audit/20261207/CONSTRUCTION_EXECUTIVE_SUMMARY.md`
- 新增：`docs/audit/20261207/CONSTRUCTION_POST_COMMIT_CONSISTENCY_REVIEW.md`

---

## 9. 结论

- 本轮只修复审计文档一致性，**未修改任何业务代码、设计原文、ORM、迁移、API、前端或 Docker/生产配置**。
- **未执行任何 DDL/DML**；**未创建数据库表**。
- Design Gate 仍为 `PENDING_OWNER_REVIEW`；**B1/B2/B3 均未授权**。
- PD-15 只阻断 P3 库存/调拨，不阻断 B1 第一批 9 表。
- 最终提交后立即停止，等待负责人独立审查。
