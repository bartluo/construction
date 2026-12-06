# 成本归集规则矩阵

> 本文件为 P0-B Design Review 修订版。决策状态：ACCEPTED=已批准；PROPOSAL=建议；OPEN=待决策；DEFERRED=延期；UNKNOWN=证据不足。

## 1. 基本原则

1. ActualCost 是唯一实际成本事实表，只追加，不更新、不删除。
2. 所有归集必须有来源单据、来源行、WBS、期间、科目、数量、单价或金额。
3. 同一来源行只能归集一次，使用幂等键防重复（多行幂等模型见第 3 节）。
4. 错误归集使用负数冲正事实，并引用原事实 ID（见第 4 节）。
5. 已关账期间不能改写，只能 reopen 或在下期调整。
6. 金额使用 Decimal 和 numeric(18,2)，单价 numeric(18,4)。

## 2. 归集矩阵

| 来源 | 来源单据 | 成本科目 | WBS | 期间 | 归集规则 |
|---|---|---|---|---|---|
| 人工工时 | 工时记录/考勤汇总 | 人工 | 必须 | 月 | 工时 × 人工单价；班组无法直接到任务时按工时系数分摊到 WBS，分摊规则需审批 |
| 材料领用 | MaterialIssue + StockMove | 材料 | 必须 | 月 | 出库数量 × 批次单位成本（计价方法见第 6 节）；退库生成相反方向事实 |
| 机械台班 | PlantHour | 机械 | 必须 | 月 | 台班数 × 台班费率 + 可归属油耗；租赁机械按合同单价 |
| 分包计量 | SubContract 计量单 | 分包 | 必须 | 月 | 按审批计量金额；计量口径待确认，暂支持比例/实物量/节点三类 |
| 费用报销 | 报销单 | 管理费用/规则指定科目 | 能归属则必填，不能归属按审批分摊 | 月 | 按费用类型映射科目；项目公共费用按预算或工程量权重分摊 |
| 采购入库 | GoodsReceipt/StockBatch | 材料/存货 | 订单行有 WBS 时必填 | 月 | **入库先形成存货，领料时进成本**；直送场景可按规则直接归集 |
| 调整分录 | 成本调整单 | 指定科目 | 必须 | 月 | 仅成本员发起、管理层审批，记录原因和附件 |

## 3. ActualCost 多行幂等模型（统一，ACCEPTED 修订）

### 3.1 统一幂等键

**唯一约束（数据库）**：

```sql
UNIQUE (tenant_id, idempotency_key)
```

**幂等键内容（应用生成）**：

```text
{source_type}:{source_id}:{source_line_id}:{posting_type}
```

- `source_type`：labor/material/plant/subcontract/expense/adjustment。
- `source_id`：来源单据主键（如领料单、台班单）。
- `source_line_id`：来源单据行 ID；**同一单据不同行生成不同事实，幂等键不同**。
- `posting_type`：normal（正常归集）/ reversal（冲正）。
- 原文档的 `{tenant_id}:{source_type}:...` 前缀已废弃——tenant_id 已作为唯一约束的一部分，不再拼进键值。

### 3.2 约束规则

1. 同一来源单据可以有多条来源行，每行独立生成 ActualCost。
2. 同一来源行不能因重试/并发/Worker 重放重复生成 normal 事实（由 `(tenant_id, idempotency_key)` 唯一约束兜底）。
3. **删除原 `UNIQUE (source_type, source_id, posting_type)`**：该约束不允许同一来源多行，与多行模型冲突。
4. 冲正事实使用**新的幂等键**（posting_type=reversal），与对应 normal 事实的键不同，可独立存在。
5. 幂等重试：先按 idempotency_key 查询，命中则直接返回既有事实；并发冲突由唯一约束 + 事务回滚处理。

### 3.3 正常归集时序

```text
1. 来源单据过账（领料/台班/计量/报销）
2. 生成 ActualCost（idempotency_key = source_type:source_id:line_id:normal）
3. 写 Outbox 事件（同事务）
4. 提交；任何一步失败整事务回滚，重试不产生重复
```

### 3.4 冲正时序

```text
1. 发起冲正申请（原因、金额、审批）
2. 生成新 ActualCost 事实：
   idempotency_key = source_type:source_id:line_id:reversal
   posting_type = reversal，amount = 负数
   reversal_of_id = 原 normal 事实 id
   reversal_amount = 本次冲正金额（绝对值）
3. 写 Outbox 事件（同事务）
```

### 3.5 部分冲正（PROPOSAL，待确认）

- **允许部分冲正**（PROPOSAL）：可对原事实的金额/数量进行部分冲正。
- **累计限制**：原事实的已冲正金额合计不得超过原事实金额。数据库用约束或应用事务锁保证；建议在原事实行记录 `reversed_amount` 累计值，冲正事务内 `SELECT ... FOR UPDATE` 校验。
- 多次部分冲正各自生成独立 reversal 事实，均引用同一 `reversal_of_id`。
- 冲正后原事实保持原样（只追加原则），EVM/报表汇总时把 normal 与 reversal 事实合并计算净值。
- 部分冲正是否允许数量/金额分离冲正：**OPEN**（见 P0_B_OPEN_DECISIONS）。

## 4. 冲正与调整

| 场景 | 处理 |
|---|---|
| 领料单错误且未关账 | 作废来源单，生成反向 StockMove，再生成冲正 ActualCost（引用原事实） |
| 台班金额错误 | 原台班单反过账，新建正确台班单；保留审计链 |
| 已关账后发现错误 | 下期成本调整单，或经审批 reopen 期间后重算 |
| 分摊规则变化 | 不重写历史；新版本只影响后续期间，经审批才可重算未关账期间 |
| 部分冲正 | 允许（PROPOSAL），累计金额受原事实约束 |

## 5. 期间和月结（统一状态机，ACCEPTED）

### 5.1 状态机

```mermaid
stateDiagram-v2
  [*] --> open
  open --> closing: 成本员发起关账
  closing --> closed: 管理层批准
  closing --> open: 失败/撤销（记录原因）
  closed --> reopened: 管理层审批 reopen（需原因）
  reopened --> closing: 重跑月结
  reopened --> closed: 批准
```

### 5.2 边界规则

1. **谁发起关账**：成本员（`cost:period:close` 发起）。
2. **谁批准关账**：公司管理层（`cost:period:close` 审批，或专门审批节点）。
3. **关账前检查**：未归集来源、无 WBS 单据、负库存、科目缺失、金额为零单据；存在未决项时阻止进入 closing。
4. **closing 期间是否允许普通业务过账**：**禁止**；只允许系统补偿任务（归集补跑、EVM 重算）。
5. **系统补偿任务范围**：幂等归集、EVM 物化、差异报告生成。
6. **月结失败如何恢复**：closing → open（自动/人工），从失败步骤重跑，所有步骤幂等；失败原因入日志与 period_closes 记录。
7. **reopen 审批与原因**：必须管理层审批 + 原因；reopen 后期间回 open 状态允许补录与调整。
8. **reopen 后如何重新关账**：再次走 closing → closed。
9. **已关账期间错误调整**：优先下期调整单；确需 reopen 按规则 7。
10. **EVM 重算版本**：每次重算生成新 `calculation_version`，历史版本保留，不覆盖。

### 5.3 并发边界

- 期间状态行加锁（`SELECT ... FOR UPDATE`）后再做状态迁移，防止并发过账与关账竞态。
- 业务过账前校验期间状态 ≠ closing/closed（reopened 除外）；校验与写入在同一事务内完成。

## 6. 库存批次成本与价税边界

### 6.1 业务边界（ACCEPTED）

| 动作 | 库存/成本处理 |
|---|---|
| 采购入库 | 形成存货（StockBatch + 入库 StockMove），**不直接进项目成本** |
| 领料出库 | 形成项目实际成本（出库 StockMove → 成本归集） |
| 退库 | 反向库存流水；已归集成本生成冲正 |
| 退货 | 生成退货出库流水，关联收货行与供应商；已归集成本冲正 |
| 调拨 | 只改变仓库归属，**不得无故产生项目成本** |
| 报损/盘亏 | 单独业务原因 + 审批；生成 adjust/out 流水并触发成本调整 |
| 盘盈 | 单独审批后生成 adjust/in 流水；**不得伪造成采购入库** |

### 6.2 库存计价方法（OPEN，不得擅自批准）

候选方案与影响：

| 方案 | 说明 | 优点 | 缺点/风险 |
|---|---|---|---|
| 移动加权平均 | 每次入库重算批次/物料均价 | 计算简单、常用 | 月末价格波动、跨期一致性需处理 |
| FIFO 先进先出 | 按批次顺序出库计价 | 成本流直观 | 需批次粒度跟踪，退货/冲正复杂 |
| 个别计价 | 每批锁定单价 | 精确追溯 | 数据维护成本高，需人工指定批次 |

- 决策状态：**OPEN**（原始文件无足够业务依据）。
- 建议方案（PROPOSAL）：MVP 先采用**移动加权平均（按仓库+物料）**，P3 前由业务负责人确认。
- 风险：若选择 FIFO，批次成本与退货规则需同步细化；若选择个别计价，领料需强制指定批次。
- 最迟决策阶段：P2（成本归集依赖批次单价）之前。

### 6.3 价税规则（OPEN，不得擅自批准）

必须区分：含税金额、不含税金额、税额、税率、税额舍入、进项税是否进入存货成本。

- 字段建议（PROPOSAL）：采购与结算单据统一记录 `amount_excluding_tax`、`tax_amount`、`tax_rate`、`amount_including_tax`；舍入规则待确认。
- **进项税是否进入存货成本**（含税入账 vs 价税分离）：**OPEN**，直接影响 MaterialIssue 成本金额与采购结算，需财务负责人确认。
- 电子发票对接范围：OPEN（见 P0_B_OPEN_DECISIONS）。

## 7. EVM 口径

| 指标 | 公式/口径 |
|---|---|
| PV | 当前截止日期计划预算值，来自冻结预算和基线 |
| EV | 已完成工作预算价值；EV=预算 × 经确认进度百分比，或按完成工程量 × 预算单价 |
| AC | ActualCost 累计金额（normal + reversal 净值） |
| SV | EV - PV |
| CV | EV - AC |
| SPI | EV / PV；PV=0 时不给除法结果，标记不可计算 |
| CPI | EV / AC；AC=0 且 EV>0 时标记不可直接比较 |
| TCPI | (BAC-EV)/(BAC-AC)，BAC 为项目总预算 |

累计值和期间值分开存储；EVM 物化表可重建，但每次重建保留 calculation_version。

## 8. 待确认（汇总）

1. 公共管理费分摊权重：预算占比、工程量占比或人工工时占比（OPEN）。
2. 分包计量的正式口径（OPEN）。
3. 租赁机械油耗是否单独进材料/机械科目（OPEN）。
4. 税务价税分离口径和电子发票对接范围（OPEN，见第 6.3 节）。
5. 库存计价方法（OPEN，见第 6.2 节）。
6. 部分冲正的数量/金额分离规则（OPEN，见第 3.5 节）。

## 9. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | 统一幂等键与多行模型；删除矛盾唯一约束；冲正模型（部分冲正）；库存成本边界；计价/价税标 OPEN；月结状态机统一 | BLOCKER-06；ISSUE-01/02/04 | ACCEPTED（模型统一）；OPEN（计价/价税/口径） |
