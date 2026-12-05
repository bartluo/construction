# 数据库设计规范

## 1. 基础约定

- 数据库：PostgreSQL 16。
- 主键：默认 `uuid`，字段名 `id`，应用生成 UUID v7（PROPOSAL，兼顾排序与分布式唯一性）。
- 租户字段：所有公司级和项目级业务表包含 `tenant_id`，项目级表同时包含 `project_id`。
- 时间：`created_at timestamptz NOT NULL DEFAULT now()`、`updated_at timestamptz NOT NULL DEFAULT now()`。
- 软删除：主数据可用 `deleted_at timestamptz NULL`；事实流水、成本、库存、审计不软删除。
- 乐观锁：核心主数据和单据包含 `version integer NOT NULL DEFAULT 1`。
- JSONB：仅用于特征、快照、扩展属性；可过滤字段必须提升为独立列。

## 2. 精度规范

| 类型 | 数据库类型 | Python 类型 | 规则 |
|---|---|---|---|
| 金额 | `numeric(18,2)` | `Decimal` | 禁止 float；舍入规则统一 ROUND_HALF_UP |
| 单价 | `numeric(18,4)` | `Decimal` | 支持四位小数 |
| 数量/工程量 | `numeric(18,4)` | `Decimal` | 单位换算后保留四位 |
| 百分比 | `numeric(9,6)` | `Decimal` | 存储 0-1 比例，例如 95% 存 0.95 |
| 汇率/系数 | `numeric(18,8)` | `Decimal` | 多币种未启用前仅预留 |

## 3. 编号、状态与审计

- 所有业务单据有唯一编号，唯一键为 `(tenant_id, doc_number)`。
- 编号由 `DocumentSequence` 按租户、单据类型、期间生成。
- 状态使用小写英文枚举字符串，配合 PostgreSQL CHECK。
- 所有写操作记录 `created_by`、`updated_by`；关键状态变化写 AuditLog。
- 来源单据采用 `(source_type, source_id)`，并对成本归集建立唯一键防重复。

## 4. 多租户与 RLS

每张业务表启用租户隔离：

```sql
ALTER TABLE schema.table ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON schema.table
USING (tenant_id = current_setting('app.tenant_id')::uuid);
```

项目级表追加项目范围策略。数据库连接从连接池取出后必须设置 `app.tenant_id`、`app.user_id`、`app.project_scope`，请求结束重置。

**RLS 是最后一道防线，不替代 API 和服务层授权。**

## 5. 索引策略

- 外键默认建索引。
- 租户、项目、状态、期间、单据编号、来源单据建立复合索引。
- 财务和库存查询优先建 `(tenant_id, project_id, period)`、`(tenant_id, project_id, wbs_id)`。
- 唯一约束必须包含 `tenant_id`，避免跨租户编号冲突。
- 大表归档按期间分区（PROPOSAL：ActualCost、StockMove、AuditLog 从 P2/P3 评估分区）。

## 6. 事务边界

| 操作 | 事务要求 |
|---|---|
| 采购订单审批 | 订单状态、Outbox 事件同事务 |
| 收货入库 | 收货行、库存批次、库存流水、Outbox 同事务 |
| 领料出库 | 领料单、批次余额、流水、Outbox 同事务，对批次加行锁 |
| 成本归集 | ActualCost、幂等记录、Outbox 同事务 |
| 月结 | 期间状态、归集任务、EVM 物化版本同事务或可恢复 Saga |

## 7. 数据生命周期

| 数据 | 保留策略 |
|---|---|
| AuditLog / BusinessEventLog | 最少 10 年，不提供物理删除接口 |
| ActualCost / StockMove | 永久保留，更正只追加冲正事实 |
| 单据附件 | 业务单据存续期在线，归档后转低价存储 |
| ImportJob / ImportError | 原始文件保留 3 年，错误报告保留 3 年 |
| Notice / Notification | 已读 180 天后可归档 |
| 临时导入会话 | 24 小时未确认自动清理 |

## 8. 迁移规范

1. Alembic 迁移必须可审查、可回滚；不可逆迁移需在 ADR 说明备份和恢复方案。
2. 大表索引使用 `CONCURRENTLY`，并拆分为迁移步骤。
3. 枚举新增优先兼容旧数据；删除枚举值必须先做数据清洗。
4. 每个迁移在空库和带样本库的 PostgreSQL 16 中验证。
5. P0-P5 每个阶段只允许该阶段 backlog 声明的数据变更。
