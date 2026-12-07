# Construction G0 最终一致性修正报告（001）

**任务编号：** CONSTRUCTION-G0-FINAL-CONSISTENCY-002
**修正基线：** `1c4f3cc525ddea4fde98c7b3190030172a272bc0`
**父提交：** `1c4f3cc525ddea4fde98c7b3190030172a272bc0`
**性质：** 只读复核 + 最小文档修正；**不是 Design Gate PASS，不是 B1 授权**

> **后续状态说明（2026-12-07）：** 本报告是历史一致性快照，保留原状。技术负责人已随后在唯一主决策文件 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md` 中对 GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 作出正式技术决定（`TECHNICAL_DECISION_MADE`）；项目负责人签署待定，SCOPE/PD-15 均未 CLOSED。本报告第 7 节所列 SCOPE/PD-15 “OPEN” 为当时状态，当前技术决定状态以主文件与 2026-12-07 同步后的审计文档为准；Design Gate 仍 HOLD，B1/B2/B3 仍 NOT AUTHORIZED。

---

## 1. 本轮基线

| 项目 | 实际结果 |
|---|---|
| 修改前 HEAD | `1c4f3cc525ddea4fde98c7b3190030172a272bc0` |
| 父提交 | `1c4f3cc525ddea4fde98c7b3190030172a272bc0` |
| 远程 main | 与本地一致 |
| 工作区 | clean |
| 提交数 / 受控文件 | 46 / 142 |
| Markdown | 57 |

---

## 2. 修正文件清单

1. `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md`
2. `docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md`
3. `docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md`
4. 新增本报告

`README.md` 经复核已符合要求，本轮未修改。

---

## 3. §B 总说明修正前后对照

### 修正前（决策包 §B，原文）

> 以下 11 项是 P0-B 编码/迁移的前置条件；未满足时不得进入 B1 实施。

### 修正后

> **范围说明：** B-01～B-11 是 B1 相关的准备、实施和验收条件，**不能将 11 项全部理解为 B1 启动前必须完成的真实环境验证**。各项实际阶段归属以 §B.1 为准：G0 只审查设计证据；G1 确认实施授权前置条件；B1 内完成真实数据库实施和相应验证。**B-09/B-10/B-11 的真实数据库验证属于 B1 验收，不是 G0 PASS 前置；B-02 实际安装扩展、B-08 实际创建角色属于 B1 实施。**

**技术含义未改变**：B-01~B-11 的内容、状态与风险描述保持原样；仅修正阶段归属说明。

---

## 4. G1 前置条件最终清单

| 编号 | G1 授权前确认 |
|---|---|
| B-01 | PG16 测试环境版本 |
| B-02a | pgcrypto 安装许可、版本和 schema |
| B-03 | 引导密钥方案 |
| B-04 | Secret Manager 方案 |
| B-05 | TLS 方案 |
| B-06 | SQL 参数日志脱敏/关闭策略 |
| B-07 | 连接池模式（session/transaction） |
| B-08a | 5 个角色设计、成员与权限边界、NOBYPASSRLS |
| B-09a | 函数模板、固定 search_path、对象全限定 |
| B-10a | 权限模板、REVOKE/默认权限策略 |
| B-11a | fail-closed 测试场景与验收口径 |

**B1 实施与验收（不得写成 G1 前置）：**

- 实际安装 pgcrypto；
- 实际创建 5 个数据库角色；
- 实际创建函数；
- 实际验证 `pg_proc.proconfig`；
- 实际执行 REVOKE；
- 实际验证权限矩阵；
- 实际创建 RLS/FORCE RLS；
- 实际执行 fail-closed 测试。

**一致性：** 决策包 §B.1、下一阶段建议 B1-01 前置表、负责人草案 GD-05 均已使用同一清单。

---

## 5. G0 / G1 / G2 最终流程

| 阶段 | 职责 | 前置 | 当前状态 |
|---|---|---|---|
| **G0 Design Gate Review** | A 类阻断关闭；设计完整性与一致性；B-09a/B-10a/B-11a 静态设计审查；负责人书面 PASS/HOLD | A 类关闭 | **HOLD** |
| **G1 B1 Implementation Authorization** | 独立签发 B1 授权：目录、5 角色、9 表、迁移/安全基础设施、测试环境、B1 测试子集、禁止范围、验收标准 | G0 PASS | **NOT AUTHORIZED** |
| **G2 B1 Implementation Acceptance** | 真实 PG16 验证角色/pgcrypto/DEFINER/search_path/REVOKE/RLS/fail-closed/9 表/测试子集 | G1 授权 + B1 实施完成 | 未开始 |

**规则：** G0 PASS 不自动产生 G1 授权；G1 不自动授权 B2/B3；G2 不要求 B2/B3/P3 测试完成。

---

## 6. 452 条测试状态

| 项目 | 数值 |
|---|---:|
| 总数 | 452 |
| 已执行 | 0 |
| 通过 | 0 |
| 失败 | 0 |
| 跳过 | 0 |
| NOT TESTED | 452 |
| 真实 PostgreSQL 16 | 0 |
| GitHub Actions | 0 次运行（UNVERIFIED / NOT RUN） |

**B1 测试边界：**

- B1 只执行 G1 冻结的子集，不要求全部 452 条。
- T-451 为方案 A **必测**；T-452 为方案 B **条件测试**，不纳入 B1 必测。
- 静态设计审查不计为真实 PG 测试通过。

---

## 7. SCOPE-OPEN 状态

| 编号 | 状态 |
|---|---|
| SCOPE-OPEN-01 `user_roles.supplier_id` | **OPEN** |
| SCOPE-OPEN-02 `companies` RLS | **OPEN** |
| SCOPE-OPEN-03 `audit_logs.actor_id` FK | **OPEN** |
| SCOPE-OPEN-04 `idempotency_records` TTL | **OPEN** |
| SCOPE-OPEN-05 第一批 9 表冻结 | **OPEN** |
| PD-15 库存 RLS | **OPEN**；不阻断第一批 9 表 |

**GD-02/GD-03/GD-04 仅为技术建议，不构成批准，不改变上述 OPEN 状态。**

---

## 8. Design Gate 与实施授权状态

| 项目 | 状态 |
|---|---|
| Design Gate / G0 | **HOLD** |
| G1 / B1 | **NOT AUTHORIZED** |
| B2 / B3 | **NOT AUTHORIZED** |
| ORM / Alembic / DDL / DML | **NOT AUTHORIZED / 未执行** |
| 负责人签字/批准日期 | **未填写** |

---

## 9. 全局关键词搜索结果

| 关键词 | 结果 |
|---|---|
| `448` | 当前活跃文档（README、决策包、下一阶段建议、负责人草案）**0 处**；历史审计报告/测试计划中的 448 为历史时点或编号区间，保留不改 |
| `452` | 当前统一为 452；0 执行；NOT TESTED 452 |
| `B1-01` | 已改为“实施授权确认与环境准备”，不再含 Gate 决策 |
| `G0 PASS` | 明确“不自动授权 B1” |
| `G1` | 明确“不自动授权 B2/B3” |
| `G2` | 明确为真实 PG 验收 |
| `NOT AUTHORIZED` | B1/B2/B3 全部保持 |
| `NOT TESTED` | 452 条全部保持 |
| `SCOPE-OPEN-01/02/05` | 全部保持 OPEN |
| PD-15 | 保持 OPEN；不阻断 9 表 |

---

## 10. 边界声明

- 未修改源代码、ORM、Alembic、API、前端、Worker、Docker/生产配置。
- 未创建/修改数据库角色、表、索引、函数、触发器。
- 未连接数据库，未执行 DDL/DML。
- 未启动 B1/B2/B3。
- 未关闭任何 SCOPE-OPEN/PD/OI。
- 未宣布 Design Gate PASS，未签发 B1/B2/B3 授权。
- 未改变 452 条测试的 0 执行状态。

---

## 11. Git

- 修改前 HEAD：`1c4f3cc525ddea4fde98c7b3190030172a272bc0`
- 本轮提交 SHA / parent：以最终 Git 提交与执行结果为准（报告不写入自身未产生的 SHA）。
