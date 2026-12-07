# Construction G0 Design Gate 流程闭环修正报告（001）

**任务编号：** CONSTRUCTION-G0-GATE-REMEDIATION-001
**修正基线：** `9490cdf8da415ffd719c3bafd3de0424c50371b8`
**父提交：** `40cc4091d98483988cc7def3f89b65c471ce74c4`
**性质：** 工程治理/流程/审计文档修正；**不是 Design Gate PASS，不是 B1 授权**

---

## 1. 修正前状态

- B1-01 承担 Design Gate 决策，B1 退出条件又要求 Gate PASS → 循环依赖。
- B-02~B-08 被整体写成 B1 启动前置，其中角色创建/扩展安装只能在 B1 内完成。
- `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` 仍保留 448 条口径与“R16 pending”旧描述。
- README 将“负责人完成 Design Gate 书面审议”写成未来条件，易被读成尚未审议。
- 452 条测试未定义 B1 子集，存在“B1 前执行全部测试”的误读风险。

---

## 2. G0-01：Gate / B1 流程闭环

### 修正前

```
B1-01 负责人审查 R16 并作出 Design Gate 决定
...
B1 退出条件：Design Gate PASS 且远程可审查
```

### 修正后

- 新增 **G0 Design Gate Review**：只审设计完整性、一致性、A 类阻断、B-09a/B-10a/B-11a 静态证据；负责人书面 PASS/HOLD。
- 新增 **G1 B1 Implementation Authorization**：G0 PASS 后独立签发授权；明确目录、5 角色、9 表、迁移/安全基础设施、测试环境、B1 测试子集、禁止范围、验收标准。
- 新增 **G2 B1 Implementation Acceptance**：真实 PG16 验证角色/pgcrypto/DEFINER/search_path/REVOKE/RLS/fail-closed/9 表/测试子集。
- **B1-01 改为“实施授权确认与环境准备”**，不再承担 Gate 决策。
- **B1 退出条件改为**：G1 授权存在、空库可迁移、授权测试通过、安全/RLS/上下文/fail-closed 验收、验收报告；**不再要求 Gate PASS**。

**对照：**

| 项 | 修正前 | 修正后 |
|---|---|---|
| Gate 决策位置 | B1-01 内部 | G0（B1 之前） |
| B1 启动 | 要求 B1-01 先做 Gate 决策 | 要求 G0 PASS + G1 授权 + B 类确认 |
| B1 退出 | 要求 Gate PASS | 要求 G1 授权 + G2 验收 |
| 循环 | 存在 | 已消除 |

---

## 3. G0-02：B-01~B-11 前置拆分

已在 `CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md` 增加 **B.1 G0/G1/B1 前置拆分**：

| 条件 | G0 | G1 | B1 实施/验收 |
|---|---|---|---|
| B-02 pgcrypto | 审设计依赖 | 确认允许安装/版本/schema | 安装并验证 |
| B-08 角色 | 审 5 角色/NOBYPASSRLS | 确认角色清单/成员/边界 | 创建角色/GRANT/查 `pg_roles` |
| B-09 search_path | 静态审 DDL/全限定 | 批准函数模板 | 创建函数/查 `proconfig` |
| B-10 REVOKE PUBLIC | 静态审 REVOKE | 批准权限模板 | 执行/查权限矩阵 |
| B-11 fail-closed | 审失败关闭矩阵 | 批准测试场景 | 创建 RLS/函数并真实 PG 测试 |

其余 B-01/B-03~B-07 已按“G1 确认 → B1 实施/验收”拆分。**G0 不再要求角色已创建、扩展已安装或 `proconfig` 已存在。**

---

## 4. G0-03：452 条测试口径

**当前事实（未改变）：**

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

**修正：**

- 清理 `CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md` 中的 448 旧口径（项目现状、B1 测试、退出条件、前置依赖、结论）。
- 明确 B1 只执行冻结子集，不要求全部 452 条。
- 新增 B1 测试子集表：

| 类别 | 必测/条件 |
|---|---|
| 安全基础设施（角色/扩展/上下文/proconfig/REVOKE） | 必测 |
| 上下文 T-410/T-449/T-450 | 必测 |
| 9 表 T-01~T-15 相关项、T-404~T-413 | 必测 |
| RLS/FORCE RLS 跨租户/跨项目/无上下文 | 必测 |
| cp_audit_ro T-272/T-451（A~E） | **必测** |
| 权限/EXECUTE T-238/T-303/T-353/T-414 | 必测 |
| T-452 方案 B | **条件测试，不纳入 B1** |

- 具体编号由 G1 授权记录冻结；未冻结编号不得猜测。

---

## 5. G0-04：README 状态说明

**修正前：** “只有负责人完成 Design Gate 书面审议、明确批准范围、签发独立 B1 实施授权并确认前置条件后，才允许开始 B1。”

**修正后：** 明确“负责人已作出 HOLD；HOLD 不是有条件通过；未来只有重新审议并书面 PASS，才进入 G1 B1 授权审查；PASS 不自动产生实施授权；B1 必须有独立授权，B2/B3 分别授权；当前只允许审计、复核和文档修正。”

---

## 6. 状态确认

| 项目 | 状态 |
|---|---|
| Design Gate | **HOLD**（未 PASS） |
| G0 | **HOLD** |
| G1 / B1 | **NOT AUTHORIZED** |
| B2 / B3 | **NOT AUTHORIZED** |
| ORM / Alembic / DDL / DML | **NOT AUTHORIZED / 未执行** |
| SCOPE-OPEN-01 | **OPEN** |
| SCOPE-OPEN-02 | **OPEN** |
| SCOPE-OPEN-03 | **OPEN** |
| SCOPE-OPEN-04 | **OPEN** |
| SCOPE-OPEN-05 | **OPEN** |
| PD-15 | **OPEN**；不阻断 9 表，库存/调拨前必须决策 |
| 测试 | 452 / 0 执行 / 452 NOT TESTED |
| 真实 PG 业务表 | 0 |

---

## 7. 修改文件

1. `docs/audit/20261207/CONSTRUCTION_NEXT_PHASE_RECOMMENDATION.md`
2. `docs/audit/20261207/CONSTRUCTION_DESIGN_GATE_DECISION_PACKAGE.md`
3. `README.md`
4. 新增 `docs/audit/20261207/CONSTRUCTION_G0_OWNER_DECISION_DRAFT_001.md`
5. 新增本报告

未修改：源代码、ORM、Alembic、API、前端、Worker、Docker/生产配置、04/05/06/08/14 设计原文、测试计划。

---

## 8. 边界声明

- 本轮未创建/修改数据库角色、表、索引、函数、触发器。
- 未连接数据库，未执行 DDL/DML。
- 未启动 B1/B2/B3。
- 未关闭任何 SCOPE-OPEN/PD/OI。
- 未宣布 Design Gate PASS，未签发 B1 授权。
- 未改变 452 条测试的 0 执行状态。

---

## 9. Git

- 修改前 HEAD：`9490cdf8da415ffd719c3bafd3de0424c50371b8`
- 本轮提交 SHA / parent：以最终 Git 提交与执行结果为准（报告不写入自身未产生的 SHA，避免循环引用）。
