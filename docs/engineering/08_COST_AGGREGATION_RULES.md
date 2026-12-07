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

## 3. ActualCost 多行幂等与冲正模型（Round 3 完整版，ACCEPTED）

### 3.1 唯一约束

```sql
UNIQUE (tenant_id, idempotency_key)
```

### 3.1.1 字段定义统一表（Round 5，R5-B05）

| 字段 | 真实列 | 类型 | NULL | 默认 | CHECK | UNIQUE/部分唯一索引 | 外键 | 派生 |
|---|---|---|---|---|---|---|---|---|
| id | 是 | uuid | 否 | - | - | PRIMARY KEY | - | 否 |
| tenant_id | 是 | uuid | 否 | - | - | - | → companies(id) | 否 |
| project_id | 是 | uuid | 否 | - | - | - | → projects(tenant_id, project_id) | 否 |
| wbs_id | 是 | uuid | 否 | - | - | - | → wbs(tenant_id, project_id, id) | 否 |
| task_id | 是 | uuid | 可空 | NULL | - | - | → tasks(tenant_id, project_id, id) | 否 |
| category_id | 是 | uuid | 否 | - | - | - | → cost_categories(tenant_id, id) | 否 |
| source_type | 是 | varchar | 否 | - | CHECK in (labor/material/plant/subcontract/expense/adjustment) | - | - | 否 |
| source_id | 是 | uuid | 否 | - | - | - | - | 否 |
| source_line_id | 是 | uuid | 可空 | NULL | - | - | - | 否 |
| qty | 是 | numeric(18,4) | 否 | 0 | - | - | - | 否 |
| unit_price | 是 | numeric(18,4) | 否 | 0 | - | - | - | 否 |
| amount | 是 | numeric(18,2) | 否 | - | 见 3.1.2 | - | - | 否 |
| currency | 是 | varchar(3) | 否 | 'CNY' | - | - | - | 否 |
| posting_type | 是 | varchar | 否 | - | CHECK in (normal, reversal) | - | - | 否 |
| reversal_of_id | 是 | uuid | 可空（normal 为 NULL） | NULL | CHECK（见 3.3） | - | `(tenant_id, reversal_of_id)` → actual_costs(tenant_id, id) | 否 |
| reversal_request_id | 是 | uuid | 可空（normal 为 NULL，reversal 必填） | NULL | - | FK → actual_cost_reversal_requests(id)（Round 8：请求幂等由请求主表 idempotency_key 承担，无部分唯一索引） | - | 否 |
| idempotency_key | 是 | varchar(255) | 否 | - | - | `UNIQUE (tenant_id, idempotency_key)` | - | 否 |
| **reversal_amount** | **否（派生值）** | numeric(18,2) | - | - | - | - | - | **是：`ABS(amount)`（仅对 posting_type='reversal' 行有效）** |
| reversed_amount（原事实累计已冲正） | 否（不落列） | numeric(18,2) | - | - | - | - | - | 是：`SUM(ABS(amount)) WHERE reversal_of_id=:原事实id`（锁内计算，禁止 UPDATE 原事实） |

> **统一口径（Round 5）**：`reversal_amount` 与 `reversed_amount` 均为**派生值**，不是数据库列；所有 SQL 一律用 `ABS(amount)` 与 `SUM(ABS(amount))` 表达，不得当作真实字段查询。

### 3.1.2 金额与数量方向（行内 CHECK）

```sql
CONSTRAINT chk_actual_costs_amount_sign CHECK (
  (posting_type = 'normal' AND amount >= 0 AND qty >= 0)
  OR (posting_type = 'reversal' AND amount <= 0 AND qty <= 0)
)
```

### 3.2 幂等键（normal 与 reversal 分开）

| 事实类型 | 幂等键格式 | 说明 |
|---|---|---|
| normal | `{source_type}:{source_id}:{source_line_id}:normal` | 每条来源行唯一；同一行重试/并发只生成一条 normal |
| reversal | `reversal:{request_id}:{line_no}`（Round 8） | 行级幂等：同一请求同一明细重复提交只生成一条 reversal；同一来源行可有多条 reversal（不同请求或不同行） |

- `source_type`：labor/material/plant/subcontract/expense/adjustment。
- `source_id`：来源单据主键；`source_line_id`：来源单据行 ID。
- 原文档的 `{tenant_id}:...` 前缀已废弃——tenant_id 已作为唯一约束一部分。

**幂等标识的统一模型（Round 8，R8-B05 三层模型）**：

| 层级 | 标识 | 生成规则 | 唯一约束 | 用途 |
|---|---|---|---|---|
| 请求主表 | request_id（UUID） | 每次冲正请求生成 | `UNIQUE (tenant_id, idempotency_key)`，键=`reversal_request:{request_id}` | 请求级幂等 |
| 请求明细 | 行级 idempotency_key | `reversal:{request_id}:{line_no}` | `UNIQUE (tenant_id, idempotency_key)` | 明细级幂等 |
| ActualCost 事实 | 事实 idempotency_key | normal：`{source_type}:{source_id}:{source_line_id}:normal`；reversal：`reversal:{request_id}:{line_no}` | `UNIQUE (tenant_id, idempotency_key)` | 事实级幂等 |

> 旧的 `reversal:{reversal_request_id}` 单键规则（Round 4-6）已废弃；ActualCost 事实不再使用部分唯一索引 `uq_actual_costs_reversal_request`，改为与冲正明细行同键。normal 与 reversal 的幂等键空间互不重叠（前缀不同）。
>
> **R13-B05 补充**：reversal fact 与 request_line 共享同一 idempotency_key 且双方各有 `UNIQUE (tenant_id, idempotency_key)`，因此数据库触发器按该键精确定位明细行（至多一行），不得按 `(request_id, original_fact_id)` 做 SELECT INTO——该组合无 UNIQUE，在同一请求重复引用同一原事实时会抛 too_many_rows。是否允许该重复场景为 **PD-14 OPEN**，决策前不得新增对应唯一约束。

> **R14-B05 补充（request_line 不可变 + 幂等参数一致性）**：
> 1. `actual_cost_reversal_request_lines` 的关键关联列 `tenant_id / request_id / line_no / original_fact_id / idempotency_key / project_id` 在任何 UPDATE 下均不可变；`reversal_fact_id` 只允许 NULL→非 NULL 一次回填，已回填后禁止改向或清空。对象层以列级 `GRANT UPDATE (reversal_fact_id, status)` 收敛可更新面（见 04 §6.5 R14-B05），触发器 `fn_check_reversal_line_alignment` 去掉 WHEN 过滤后对全部 UPDATE 生效做行内兜底。
> 2. `ON CONFLICT (tenant_id, idempotency_key) DO NOTHING` 只防重复插入，不校验参数。冲突/重试读回既有 line+fact 后，必须逐项比对 9 个参数：request_id、line_no、original_fact_id、project_id、amount（ABS）、qty（ABS）、idempotency_key、reversal_request_id、reversal_of_id。全等才幂等返回既有结果；任一不一致即按冲突拒绝（409/业务冲突码），**不得静默返回旧数据，也不得用本次参数覆盖既有行**。
> 3. 并发唯一性仅由 line 与 fact 各自的 `UNIQUE (tenant_id, idempotency_key)` 负责；触发器内 EXISTS 仅为串行友好报错，不是并发保障。PD-14、PD-06 继续 OPEN，本轮不作业务决策。

> **R15-B05 补充（更正 R14 的两处结论）**：
> 1. **九参数比较不能由 R14 读回 SQL 证明**：R14 SQL 未读取 `line.reversal_amount / line.reversal_qty`，也未绑定本次请求的 request_id/line_no/amount/qty。R15 的完整读回 SQL 见 04 §6.5「R15-B05」，其输入参数必须显式绑定，输出逐项布尔值；判定规则为：无既有行→按插入结果处理；有 line 无 fact→fail-closed；九参数全等且事实方向为 reversal（amount/qty<0、ABS 相等）→幂等 200；任一不等→409，不覆盖、不静默返回。
> 2. **request_line 状态机**（04 §6.5 `fn_check_reversal_line_status`）：pending→completed（必须已有 reversal_fact_id）；pending→cancelled / pending→failed（必须无 reversal_fact_id）；completed/cancelled/failed 终态，状态/事实指针/金额/数量冻结；completed ⇔ reversal_fact_id 非空。
> 3. **取消已回填事实的明细**：pending→cancelled 且 reversal_fact_id 非空时 fail-closed 拒绝；是否必须自动生成反向冲销事实由业务决定（**PD-18 OPEN**）。PD-06、PD-14 继续 OPEN。

> **R16-B01/B02/B03 补充（实际成本冲正闭合）**：
> 1. **双向闭合**：`line.reversal_fact_id = fact.id` 与 `line.status='completed'` 必须同时成立；fact 存在但 line 仍 pending、completed 但指针为空、cancelled/failed 仍持有 fact 均不得提交成功。延迟触发器 `fn_check_reversal_closure()` 在 COMMIT 重新读取持久化行，部分闭合事务整体失败。
> 2. **金额/数量**：`ABS(fact.amount)=line.reversal_amount`、`ABS(fact.qty)=line.reversal_qty`；fact 为负、line 为正；首次 fact INSERT、line 回填、状态转 completed、COMMIT 四个事件都校验；已生成 fact 后禁止修改 line 金额/数量，pending→completed 同语句也不得改。
> 3. **幂等读回**：04 §6.5 的 16 项条件全部为真才可 `is_idempotent_success=true`；任何一项为假 → 409，不静默返回旧事实。九参数比较必须覆盖本次输入与持久化 line/fact，不能只证明 line 与 fact 彼此自洽。
> 4. PD-06、PD-11、PD-12、PD-13、PD-14、PD-15、PD-16、PD-17、PD-18、PD-19 全部保持 OPEN。

### 3.3 约束规则

1. 同一来源单据可有多行，每行独立生成 normal 事实。
2. 同一来源行不能重复生成 normal（唯一约束兜底）。
3. **删除原 `UNIQUE (source_type, source_id, posting_type)`**。
4. reversal 事实的幂等键与 normal 完全无关（基于 reversal_request_id），保证同一来源行可存在多条合法 reversal。
5. **行内 CHECK（只能引用本行，不能查询其他行）**：

```sql
CONSTRAINT chk_actual_costs_posting CHECK (
  (posting_type = 'normal' AND reversal_of_id IS NULL)
  OR (posting_type = 'reversal' AND reversal_of_id IS NOT NULL)
)
```

6. **跨行约束（必须用外键 + 触发器，不能用 CHECK）**：

```sql
-- 外键：reversal_of_id 必须指向真实存在的事实，且同租户
CONSTRAINT fk_actual_costs_reversal
  FOREIGN KEY (tenant_id, reversal_of_id)
  REFERENCES actual_costs (tenant_id, id)

-- 触发器：校验项目一致、币种一致、目标为 normal、禁止冲正 reversal
CREATE OR REPLACE FUNCTION fn_check_reversal_target() RETURNS trigger AS $$
DECLARE target_project uuid; target_currency varchar; target_posting varchar;
BEGIN
  IF NEW.posting_type = 'normal' THEN RETURN NEW; END IF;
  SELECT project_id, currency, posting_type
    INTO target_project, target_currency, target_posting
    FROM public.actual_costs
   WHERE id = NEW.reversal_of_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION '冲正目标事实不存在';
  END IF;
  IF target_posting <> 'normal' THEN
    RAISE EXCEPTION '禁止冲正 reversal 事实';
  END IF;
  IF NEW.project_id <> target_project OR NEW.currency <> target_currency THEN
    RAISE EXCEPTION '冲正事实必须与原事实同项目、同币种';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Round 9（R9-B05 §5.4）：请求/明细/原事实/reversal 事实项目归属一致性
CREATE OR REPLACE FUNCTION fn_check_reversal_request_project() RETURNS trigger AS $$
DECLARE req_project uuid; fact_project uuid;
BEGIN
  -- 明细表：明细项目必须等于请求主表项目
  IF TG_TABLE_NAME = 'actual_cost_reversal_request_lines' THEN
    SELECT project_id INTO req_project FROM public.actual_cost_reversal_requests
     WHERE id = NEW.request_id AND tenant_id = NEW.tenant_id;
    IF NOT FOUND THEN RAISE EXCEPTION '冲正请求主表不存在或跨租户'; END IF;
    IF NEW.project_id <> req_project THEN
      RAISE EXCEPTION '冲正明细项目必须等于请求项目';
    END IF;
    -- 原事实必须同项目
    SELECT project_id INTO fact_project FROM public.actual_costs
     WHERE id = NEW.original_fact_id AND tenant_id = NEW.tenant_id;
    IF NOT FOUND THEN RAISE EXCEPTION '原始成本事实不存在或跨租户'; END IF;
    IF fact_project <> req_project THEN
      RAISE EXCEPTION '原始事实项目必须等于请求项目';
    END IF;
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- 触发器注册（Round 9 补齐）
CREATE TRIGGER trg_actual_costs_reversal_target
  BEFORE INSERT OR UPDATE ON public.actual_costs FOR EACH ROW
  EXECUTE FUNCTION fn_check_reversal_target();

CREATE TRIGGER trg_reversal_request_lines_project
  BEFORE INSERT OR UPDATE ON public.actual_cost_reversal_request_lines FOR EACH ROW
  EXECUTE FUNCTION fn_check_reversal_request_project();

-- Round 10（R10-B05）：reversal ActualCost 事实项目一致性闭环
-- 保证 request.project_id = line.project_id = original_fact.project_id = reversal_fact.project_id
CREATE OR REPLACE FUNCTION fn_check_reversal_fact_project() RETURNS trigger AS $$
DECLARE req_project uuid; original_project uuid;
BEGIN
  IF NEW.posting_type = 'normal' THEN RETURN NEW; END IF;
  IF NEW.reversal_request_id IS NULL THEN
    RAISE EXCEPTION 'reversal 事实必须携带 reversal_request_id';
  END IF;
  -- 请求主表项目
  SELECT project_id INTO req_project FROM public.actual_cost_reversal_requests
   WHERE id = NEW.reversal_request_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '冲正请求主表不存在或跨租户'; END IF;
  IF NEW.project_id <> req_project THEN
    RAISE EXCEPTION 'reversal 事实项目必须等于请求项目';
  END IF;
  -- 原事实项目（reversal_of_id）
  SELECT project_id INTO original_project FROM public.actual_costs
   WHERE id = NEW.reversal_of_id AND tenant_id = NEW.tenant_id;
  IF NOT FOUND THEN RAISE EXCEPTION '原事实不存在或跨租户'; END IF;
  IF original_project <> req_project THEN
    RAISE EXCEPTION '原事实项目必须等于请求项目';
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_actual_costs_reversal_fact_project
  BEFORE INSERT OR UPDATE ON public.actual_costs FOR EACH ROW
  EXECUTE FUNCTION fn_check_reversal_fact_project();
```

7. **reversal 事实幂等（Round 8 统一模型）**：删除 Round 4 的部分唯一索引 `uq_actual_costs_reversal_request`；reversal 事实的幂等由**冲正明细行**的 `UNIQUE (tenant_id, idempotency_key)`（键=`reversal:{request_id}:{line_no}`）承担；`reversal_request_id` 改为普通外键列，指向请求主表。

```sql
-- 请求主表幂等（请求级）
UNIQUE (tenant_id, idempotency_key)  -- 键=reversal_request:{request_id}
-- 请求明细行幂等（行级）
UNIQUE (tenant_id, idempotency_key)  -- 键=reversal:{request_id}:{line_no}
-- ActualCost reversal 事实幂等（事实级，键与明细行同键）
UNIQUE (tenant_id, idempotency_key)
```

同一冲正请求重复提交 → 命中请求主表 idempotency_key，返回既有请求结果；同一明细行重复提交 → 命中行级键，返回既有 reversal 事实；参数不一致 → 409 拒绝。
8. 原事实与冲正事实均不可 UPDATE/DELETE；**禁止在原始 ActualCost 行更新 `reversed_amount`**（不落列，累计值由查询计算）。数据库级保护见 04 §5.1.1。

### 3.4 正常归集时序

```text
1. 来源单据过账
2. 生成 ActualCost（idempotency_key = {source_type}:{source_id}:{source_line_id}:normal）
3. 写 Outbox 事件（同事务）
4. 提交；失败整事务回滚，重试不产生重复
```

### 3.5 冲正时序（含并发控制）

```text
1. 发起冲正请求（生成 request_id，写入请求主表 actual_cost_reversal_requests，idempotency_key=reversal_request:{request_id}，status=pending）
2. 按请求明细的 original_fact_id 升序，事务内 SELECT ... FOR UPDATE 锁定每个原 normal 事实行
3. 对每个原事实，锁内重新计算累计已冲正金额与数量：
     SUM(ABS(amount)) FROM actual_costs WHERE reversal_of_id = :原事实id
     SUM(ABS(qty))   FROM actual_costs WHERE reversal_of_id = :原事实id
4. 校验（同一事务内，逐行）：
     - 本次冲正金额 + 累计已冲正金额 <= 原事实 amount（否则整请求拒绝）
     - 本次冲正数量 + 累计已冲正数量 <= 原事实 qty（否则整请求拒绝）
5. 逐行插入请求明细 actual_cost_reversal_request_lines（idempotency_key=reversal:{request_id}:{line_no}）
6. 逐行插入 reversal ActualCost 事实（事实 idempotency_key 与明细行同键）：
     posting_type = reversal，amount = -金额，qty = -数量（满足 3.1.2 CHECK）
     reversal_of_id = 原事实 id，reversal_request_id = 请求主表 id
7. 逐行 UPDATE request_line SET reversal_fact_id = 事实 id, status='completed'（同一语句；R15-B05 状态机要求 completed ⇔ fact 非空）
8. 请求主表 status=completed；写 Outbox 事件（同事务）；提交
```

- 锁顺序：所有冲正事务按 original_fact_id 升序加锁，禁止按请求参数顺序或任意顺序加锁。
- 并发竞争：两个请求并发冲正同一原事实时，后提交者在锁内重新读取累计值，超限则整请求拒绝并回滚。
- 部分失败：任一明细行校验失败 → 整请求回滚（请求主表回 pending/failed，不产生部分 reversal 事实）。

### 3.6 并发冲正规则

- **锁定对象**：所有冲正事务锁同一原事实行（`WHERE id = :original_id FOR UPDATE`）。
- **锁顺序**：所有事务按原事实 id 升序加锁，禁止在冲正事务内先锁其他来源行，避免死锁。
- 两次并发冲正同一原事实：后提交者按步骤 4 在锁内重新读取累计值，超上限则拒绝。
- 幂等冲突：重复提交同一 reversal_request_id 时，唯一索引兜底返回既有事实（详见 3.6.1）。

**多原事实冲正（Round 6，R6-B05）**：一张冲正请求可能涉及多条原事实时，事务内按 `原事实 id 升序` 逐个 `SELECT ... FOR UPDATE` 加锁并校验各自剩余可冲余额；禁止按请求参数顺序或任意顺序加锁，保证全局锁顺序一致、无死锁。

### 3.8 多原事实冲正请求模型（Round 7，R7-B05）

**方案比较**：

| 方案 | request 幂等 | 一次请求多行 | 行级幂等 | 请求整体状态 | 审计追溯 | 结论 |
|---|---|---|---|---|---|---|
| A：一个 request 对应多个 reversal 行（每行 reversal_of_id） | 无法表达请求级整体状态；多行会撞 reversal 幂等键 | 难 | 难 | 无 | 中 | 拒绝 |
| **B：请求主表 + 请求明细表** | ✓ | ✓ | ✓ | ✓ | ✓ | **采用** |

**最终选择：方案 B**——新增两张表，一个冲正请求可含多行，每行生成一个 reversal ActualCost 事实。

**请求主表 `actual_cost_reversal_requests`（PROJECT_LEVEL）**：

| 字段 | 说明 |
|---|---|
| id、tenant_id、project_id | 项目级请求（请求本身归属发起项目） |
| request_number / request_id | 业务编号 / UUID |
| status | pending/completed/failed/cancelled（整体状态权威） |
| requested_by / approved_by / requested_at | 审计 |
| idempotency_key | `reversal_request:{request_id}`，`UNIQUE (tenant_id, idempotency_key)` |

**请求明细表 `actual_cost_reversal_request_lines`（PROJECT_LEVEL）**：

| 字段 | 说明 |
|---|---|
| id、tenant_id、project_id | 项目级 |
| request_id | FK → 请求主表 |
| line_no | 行号（UNIQUE (tenant_id, request_id, line_no)） |
| original_fact_id | 原 normal 事实 ID（FK → actual_costs，跨行校验同租户/项目/币种/normal） |
| reversal_fact_id | 生成的 reversal ActualCost 事实 ID（FK → actual_costs） |
| reversal_amount | 冲正金额（正数，行级；**真实列**，与 actual_costs 的派生值同名但不同对象） |
| reversal_qty | 冲正数量（正数，行级；**真实列**） |
| idempotency_key | `reversal:{request_id}:{line_no}`，`UNIQUE (tenant_id, idempotency_key)` |
| status | pending/completed/cancelled/failed；状态机见 04 §6.5 `fn_check_reversal_line_status`（pending→completed 需已回填 fact 且不得同语句改金额/数量；pending→cancelled/failed 需无 fact；终态冻结；PD-18 OPEN） |

> **R16-B02 列约束**：`reversal_amount > 0`、`reversal_qty > 0`（04 §6.5 `chk_reversal_line_amount_positive` / `chk_reversal_line_qty_positive`）。actual_costs 的 `reversal_amount` 仍是派生值 `ABS(amount)`，不是列；两者不得混用。

**R16-B01/B02：四层双向闭合与金额/数量一致性（数据库层）**：

1. **即时校验**：reversal fact INSERT 时，line 必须存在、`status='pending'`、`reversal_fact_id IS NULL`；fact 的 `reversal_request_id`、`reversal_of_id`、`idempotency_key`、`project_id` 与 line 一致；fact.amount/qty 为负，且 `ABS(fact.amount)=line.reversal_amount`、`ABS(fact.qty)=line.reversal_qty`。
2. **回填校验**：line 回填 `reversal_fact_id` 时，指针 fact 必须存在、同租户、同项目、同键、同请求/原事实，且金额/数量 ABS 一致；指针只能 NULL→非 NULL 一次。
3. **状态迁移**：pending→completed 必须已有指针；同一 UPDATE 语句禁止同时修改 `reversal_amount/reversal_qty`；已生成 fact 后任何路径都禁止改 line 金额/数量；终态冻结。
4. **COMMIT 闭合**：`fn_check_reversal_closure()` 延迟触发器重新读取持久化 line+fact；fact 存在 ⇔ line 存在且 `status='completed'`、`line.reversal_fact_id=fact.id`；pending 且无 fact 合法；pending 已有 fact、completed 无指针、cancelled/failed 持有 fact 均使事务整体失败。
5. **不依赖应用层**：上述一致性不能只靠"应用先比较再插入"，也不能只靠幂等重试读回 SQL；首次事实创建时就由数据库拒绝不一致。

**R16-B03 幂等读回（16 项）**：见 04 §6.5。成功必须同时满足 line 存在、fact 存在、line.status=completed、line.reversal_fact_id=fact.id、request_id/line_no/original_fact_id/project_id/amount/qty/idempotency_key 一致、fact.reversal_request_id/reversal_of_id 一致、fact 金额数量为负且 ABS 一致、posting_type='reversal'、原事实为 normal；任一不成立 → 409，不覆盖、不静默返回旧事实。并发唯一性仅由 `UNIQUE (tenant_id, idempotency_key)` 承担。

**关系与约束**：
- 请求整体状态 = 全部行 completed 后置 completed；任一行失败 → 整体回滚（请求保持 pending 或 failed）。
- 请求级幂等：`reversal_request:{request_id}` 唯一；同一 request_id 重试返回既有结果。
- 行级幂等：`reversal:{request_id}:{line_no}` 唯一；行重试不重复生成 reversal 事实。
- 参数一致性：同一 request_id 重试时，若明细参数（original_fact_id/金额/数量）与既有不一致 → 409 拒绝。
- 并发：多行按 `original_fact_id` 升序 `SELECT ... FOR UPDATE`；同一事实被多个请求并发冲正时，锁内校验累计。
- 金额/数量上限：每行校验 `本次 + SUM(累计) <= 原事实 amount/qty`（锁内计算）。
- Outbox：请求完成 + reversal 事实 + Outbox 事件同事务；失败回滚无孤立事件。
- PD-06（数量与金额分离冲正）**保持 OPEN**；本模型每行同时携带金额与数量，是否允许分离由业务决策。

### 3.6.1 幂等行为完整定义（Round 5，R5-B05）

**normal posting 幂等**：
- 重试同一来源行：按 `(tenant_id, idempotency_key)` 查存在 → 返回既有 normal 事实，不重复写入。
- 并发重试：唯一约束冲突 → 事务回滚 → 重试读取既有事实。

**reversal request 幂等（Round 8 三层模型）**：
- 请求级：重复提交同一 request_id → 命中请求主表 `UNIQUE (tenant_id, idempotency_key)`（键=`reversal_request:{request_id}`），返回既有请求结果。
- 明细级/事实级：同一请求同一行重复提交 → 命中明细行 `UNIQUE (tenant_id, idempotency_key)`（键=`reversal:{request_id}:{line_no}`），返回既有 reversal 事实，不重复生成。
- **请求参数一致性校验**：命中既有请求时，校验明细参数（original_fact_id/金额/数量）与既有一致；不一致 → 409 CONFLICT（不能静默返回旧结果）。
- 并发重复写入同一 request_id：唯一约束冲突 → 回滚 → 重试读取既有请求并校验参数。

**不同 request_id 的多次部分冲正**：各自独立请求，生成多条 reversal 事实；累计金额与数量不超过原事实可冲余额（§3.5 步骤 4 锁内校验）。

### 3.7 部分冲正

- 允许多次部分冲正（每次独立 request_id）。
- 累计冲正金额上限由 3.5 步骤 4 保证。
- 数量与金额分离冲正是否允许：**OPEN**（PD-06，待业务决策）。

## 4. 冲正金额与数量口径（Round 3，I07）

| 字段 | 方向 | 规则 |
|---|---|---|
| amount（normal） | 正数 | 归集金额 |
| amount（reversal） | 负数 | -冲正金额 |
| reversal_amount | 正数（绝对值） | 本次冲正金额，用于累计计算；**request_line.reversal_amount 是真实列**，actual_costs 侧同名量是派生值 |
| qty（normal） | 正数 | 归集数量 |
| qty（reversal） | 负数 | -冲正数量 |
| reversal_qty | 正数 | `request_line.reversal_qty` 真实列，与 `ABS(fact.qty)` 必须相等 |

- 原事实与冲正事实数量关系：reversal.qty 绝对值 ≤ 原事实剩余可冲数量；金额同理。
- 金额舍入：ROUND_HALF_UP，numeric(18,2)；单价 numeric(18,4)。
- 累计冲正金额 = `SUM(reversal_amount) WHERE reversal_of_id = 原事实 id`（锁内计算，见 3.5）。
- 净值计算：EVM/报表用 `SUM(amount)`（normal 正 + reversal 负）。

## 5. 期间和月结（Round 3 统一状态机，ACCEPTED）

### 5.1 状态机

```mermaid
stateDiagram-v2
  [*] --> open
  open --> closing: close_request
  closing --> closed: close_approve
  closing --> open: 失败/撤销（记录原因）
  closed --> reopened: reopen_request + reopen_approve
  reopened --> closing: 重跑月结
```

**统一口径**：`reopened` 是独立状态；期间处于 `reopened` 时允许补录与调整（业务能力等同 open），但状态标记保留 reopened 以便审计；状态图与文字一致，不允许出现"reopen 后回 open"的说法。

### 5.2 权限拆分（Round 3，B06）

| 权限点 | 角色 | 说明 |
|---|---|---|
| `cost:period:close_request` | 成本员 | 发起关账 |
| `cost:period:close_approve` | 公司管理层 | 批准关账（含金额阈值复核） |
| `cost:period:reopen_request` | 成本员 | 发起重开 |
| `cost:period:reopen_approve` | 公司管理层 | 批准重开（必须附原因） |

### 5.3 边界规则

1. 发起/批准分离：发起人与审批人不得为同一用户。
2. **关账前检查**：未归集来源、无 WBS 单据、负库存、科目缺失、金额为零单据；存在未决项阻止进入 closing。
3. **closing 期间禁止普通业务过账**；只允许系统补偿任务。
4. **补偿任务范围**：幂等归集、EVM 物化、差异报告生成；补偿任务不改变期间状态。
5. **月结失败恢复**：closing → open（自动/人工），从失败步骤重跑，所有步骤幂等；失败原因入日志与 period_closes。
6. **reopen**：必须审批 + 原因；reopened 允许补录与调整。
7. **reopen 后重新关账**：reopened → closing → closed。
8. **已关账期间错误**：优先下期调整单；确需 reopen 按规则 6。
9. **EVM 重算版本**：每次重算生成新 `calculation_version`，历史保留。

### 5.4 期间锁与事务规则（Round 3，B06）

- **同一期间锁对象**：关账、普通过账、冲正、reopen 全部先锁 `period_closes` 对应 `(tenant_id, project_id, period)` 行（`SELECT ... FOR UPDATE`）。
- **锁顺序**：先锁期间行，再锁业务行（原事实/批次等）；全系统统一该顺序，避免死锁。
- **死锁处理**：事务设置 `lock_timeout`（建议 5s）；锁等待超时回滚并返回可重试错误；重试保持同一锁顺序。
- **失败恢复**：期间状态迁移与业务写入同事务；失败回滚后状态不残留。
- **补偿任务边界**：补偿任务只读期间状态并执行幂等写入，不改变期间状态机。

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
| 2026-12-06 | P0-B Design Review Round 3 | 冲正模型完整化：reversal 独立请求 ID、重复提交幂等、多次部分冲正、累计上限（锁内 SUM）、并发锁对象与锁顺序、禁止冲正 reversal、同租户/项目/币种约束；冲正金额/数量口径；月结状态机统一 reopened、期间权限拆分 close_request/close_approve/reopen_request/reopen_approve、期间锁与死锁处理 | R3-B05/B06；R3-I07 | ACCEPTED（模型统一）；OPEN（数量/金额分离冲正 PD-06） |
