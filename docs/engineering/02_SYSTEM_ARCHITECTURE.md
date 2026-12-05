# 系统总体架构

## 1. 架构结论

**PROPOSAL**：第一版采用模块化单体（Modular Monolith）：一个 FastAPI 进程、一个 PostgreSQL 数据库、一个 Redis 基础设施，内部按业务域强边界拆模块。

不采用微服务的原因：团队预估为单人开发、业务闭环强、数据一致性要求高、早期领域边界仍可能调整。模块化单体保留未来按域拆分的可能。

```mermaid
flowchart TB
  UI[Next.js 14 Web/H5] --> GW[API Gateway/FastAPI]
  GW --> Core[core 身份/租户/RBAC/项目/附件/导入]
  GW --> Progress[progress 进度]
  GW --> Cost[cost 成本]
  GW --> Procurement[procurement 采购]
  GW --> Material[material 物料]
  GW --> Logistics[logistics 后勤]
  Progress --> EventBus[(Outbox/Redis)]
  Cost --> EventBus
  Procurement --> EventBus
  Material --> EventBus
  Logistics --> EventBus
  EventBus --> Consumers[模块内事件消费者]
  Core --> PG[(PostgreSQL 16)]
  Progress --> PG
  Cost --> PG
  Procurement --> PG
  Material --> PG
  Logistics --> PG
  Core --> Redis[(Redis 缓存/任务/幂等)]
```

## 2. 逻辑分层

| 层 | 职责 | 禁止事项 |
|---|---|---|
| Router | 请求解析、鉴权入口、OpenAPI、响应序列化 | 写业务规则、直接拼 SQL |
| Service | 用例编排、事务边界、权限和业务校验 | 跨模块直接访问 ORM 模型 |
| Domain | 实体、值对象、领域规则、状态机 | 依赖 Web/请求对象 |
| Repository | 数据访问、查询封装 | 暴露跨模块表操作 |
| Event | Outbox、事件发布订阅、幂等消费 | 用事件绕过强一致校验 |
| Infrastructure | 数据库、Redis、对象存储、任务队列、邮件 | 反向污染领域层 |

## 3. 模块职责

| 模块 | 核心职责 | 数据所有权 | 主要服务接口 |
|---|---|---|---|
| core | 租户、用户、角色、项目、成员、审计、附件、导入、通知、关账 | Company/User/Role/Project/AuditLog 等 | 身份解析、项目成员校验、权限判定、编号生成、附件管理 |
| progress | WBS、任务、逻辑关系、CPM、基线、周计划、进度、资源需求 | Wbs/Task/TaskLink/PlanBaseline/ResourceDemand 等 | WBS 查询、排程计算、基线快照、资源需求发布 |
| cost | 科目、定额、清单、预算、实际成本、EVM、现金流、变更、分包 | CostCategory/Budget/ActualCost/EarnedValue 等 | 成本归集、冲正、月结、EVM 重算、预算校验 |
| procurement | 供应商、采购需求、询价、定标、合同、订单、收货、结算付款 | Supplier/PurchaseOrder/GoodsReceipt/Settlement 等 | 采购需求处理、订单履约、三单匹配、付款申请 |
| material | 物料、仓库、批次、库存流水、领料、退料、盘点、损耗 | Material/Warehouse/StockBatch/StockMove/MaterialIssue 等 | 库存预留、入库、出库、冻结、可用量计算 |
| logistics | 机械、台班、到货预约、堆场、营地、人员、施工日志 | Plant/PlantHour/DeliveryBooking/SiteDiary 等 | 机械主数据、台班事件、预约与现场资源管理 |

## 4. 依赖方向

允许依赖：

```mermaid
flowchart LR
  core --> progress
  core --> cost
  core --> procurement
  core --> material
  core --> logistics
  progress --> procurement
  progress --> logistics
  procurement --> material
  material --> cost
  logistics --> cost
  progress --> cost
```

说明：箭头表示“调用服务或发布事件”的允许方向。为避免循环，采购不能直接写成本事实；物料和后勤发布已完成业务事件，由成本模块订阅后生成成本事实。

## 5. 事件机制

采用数据库事务内 Outbox：业务数据和 `outbox_events` 同事务提交，再由后台任务投递。消费者按事件 ID 幂等处理。

| 事件 | 发布者 | 订阅者 | 用途 |
|---|---|---|---|
| resource_demand.created | progress | procurement/material | 生成采购缺口或预留库存 |
| purchase_order.approved | procurement | material/logistics | 预备入库、到货预约 |
| goods_receipt.accepted | procurement | material/cost | 入库、采购成本确认 |
| stock_move.posted | material | cost | 材料领用成本归集 |
| plant_hour.posted | logistics | cost | 机械台班成本归集 |
| progress_report.posted | progress | cost | EV 重算 |
| period.closed | core | cost/procurement/material | 关账后限制补录和冲正 |

## 6. 事务与一致性

- 单模块内强一致：使用数据库事务。
- 跨模块最终一致：使用 Outbox 事件和幂等消费。
- 库存入库、出库、冻结必须在串行化事务或显式行锁中更新批次余额。
- 成本归集以来源单据类型、来源单据 ID、租户 ID 建立唯一幂等键。
- EVM 采用可重建物化表，重算以版本号记录，不直接覆盖历史审计轨迹。

## 7. 技术组件

| 类别 | PROPOSAL 选型 | 状态 |
|---|---|---|
| 后端 | Python 3.12 / FastAPI / SQLAlchemy 2 / Alembic / Pydantic v2 | 待 P0 落地 |
| 前端 | Next.js 14 / TypeScript / Tailwind / shadcn/ui | 待 P0 落地 |
| 数据库 | PostgreSQL 16 | 本机服务状态 UNKNOWN |
| 缓存与任务 | Redis、ARQ 或 Celery | 后台框架 ADR-009 待确认 |
| 图表 | ECharts 5 | 建议采纳 |
| 部署 | Docker Compose、Nginx、备份卷 | 待 P0 落地 |
| 包管理 | pnpm workspaces monorepo | 待授权后初始化 |
