# P0-P5 完整开发任务清单

> 任务编号格式：阶段-模块-序号，例如 `P0-CORE-01`。每个任务都应小步提交、先测试后实现。
> 任务状态：DONE（已完成）/ TODO（待做）/ REVISE（需修订）/ BLOCKED（被阻塞）/ DEFERRED（延期）。

## 1. P0 基础设施（P0-A 已完成，P0-B 为剩余任务）

> P0-A 已正式 PASS（见 P0_A_IMPLEMENTATION_REPORT.md）。以下基础设施任务标记 DONE 并引用证据；
> **不得重复建设** monorepo、FastAPI/Next.js 脚手架、Docker Compose、Redis/ARQ、本地 Storage Interface、CI 基础配置。

| Task ID | 任务 | 状态 | 输入条件 | 依赖 | 允许修改范围 | 迁移边界 | 自动化测试 | 真实 PG | RLS | 敏感数据 | 验收标准 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P0-CORE-01 | 建立 monorepo 和项目骨架 | **DONE** | P0-A 授权 | - | - | 无 | P0-A 证据 | - | - | - | 已在 P0-A 验收 |
| P0-CORE-02 | 配置 FastAPI、Pydantic、SQLAlchemy、Alembic | **DONE** | - | P0-CORE-01 | - | 无（空迁移框架） | P0-A 证据 | 是（连接测试） | - | - | 已在 P0-A 验收 |
| P0-CORE-03 | 配置 Next.js、Tailwind、shadcn/ui | **DONE** | - | P0-CORE-01 | - | 无 | P0-A 证据 | - | - | - | 已在 P0-A 验收（TanStack Query 后续按需引入） |
| P0-CORE-04 | 实现 Company/User/Role/Permission 模型 | **TODO（REVISE：按 Round 3 设计）** | 数据字典冻结（04/05 修订版） | P0-CORE-02 | apps/api/app/modules/core、alembic | 允许创建 companies/users/roles/permissions/role_permissions/user_roles 表；**P0 版 users 仅 internal，无 supplier_id** | 模型、迁移、API 集成测试 | 是 | 部分（表启用 RLS） | 密码哈希、脱敏字段 | 表类型、复合外键（目标唯一键）、唯一约束与 04/05 一致；user_type 枚举 P0 仅 internal；迁移可回滚 |
| P0-CORE-05 | 实现 JWT、Refresh Token、邮箱验证码 | **TODO** | 用户模型完成 | P0-CORE-04 | apps/api/app/modules/core（auth）、alembic | 允许认证相关表 | 登录、刷新、过期、验证码限流测试 | 是 | - | Token、验证码 | 15 分钟 Access、可撤销 Refresh、验证码限流 |
| P0-CORE-06 | 实现 Project/ProjectGroup/ProjectTeam | **TODO** | 用户权限完成 | P0-CORE-04/05 | apps/api/app/modules/core、alembic | 允许 projects/project_groups/project_teams 表 | 项目成员、跨项目访问测试、任职历史/离项撤销测试 | 是 | 是（projects 等 PROJECT_LEVEL 表） | - | projects 有 project_id 生成列；project_teams 部分唯一索引（有效任职唯一）；离项撤销项目角色（触发器） |
| P0-CORE-07 | 实现权限点、项目角色、供应商范围 | **TODO** | 角色矩阵确认（06 Round 3 版） | P0-CORE-05/06 | apps/api/app/modules/core | 权限相关表已在 CORE-04；**P0 仅建内部角色，供应商角色模型预留、P3 启用** | 12 类角色越权测试（供应商角色 P3 补测） | 是 | 是（RLS 数据范围） | 供应商敏感字段 | 权限点全部原子化（无通配符）；`cost:period:close_request/close_approve/reopen_request/reopen_approve` 拆分；系统管理员不含财务权限 |
| P0-CORE-08 | 启用 PostgreSQL RLS、数据库角色与不可变事实权限（Round 5） | **TODO** | 数据模型、项目模型、成员关系、权限模型、可信上下文全部可用 | **P0-CORE-04/06/07**（不得只依赖 CORE-04） | apps/api/app/infrastructure/db、alembic | 允许 RLS 策略与数据库角色（cp_app/cp_worker/cp_migration 等）；不可变事实表权限矩阵与触发器（04 §5.1.1/§5.1.2） | 真实 PG 隔离、上下文缺失失败关闭、并发隔离、连接池复用；cp_app/cp_worker 对 actual_costs/stock_moves/audit_logs 的 UPDATE/DELETE 被拒；outbox/business_event_logs 状态字段白名单 | 是 | 是（核心目标） | - | 事务级上下文；FORCE RLS；无上下文查询返回 0 行/写入被拒；不可变事实逐表权限与触发器生效 |
| P0-CORE-09 | 实现 AuditLog、BusinessEventLog、Outbox 骨架 | **TODO** | 基础事务可用 | P0-CORE-02/08 | apps/api/app/modules/core、alembic | 允许 audit_logs/outbox_events/business_event_logs 表 | 写操作审计和事件同事务测试；audit_logs 不可变（UPDATE/DELETE 被拒）；outbox 状态字段白名单 | 是 | 是 | 审计内容脱敏 | 审计只追加；事件幂等消费；事件主体字段不可变 |
| P0-CORE-10 | 实现 DocumentSequence 和 IdempotencyRecord | **TODO** | 单据编号规范确认（ISSUE-03 已修订） | P0-CORE-02 | apps/api/app/modules/core | 允许 document_sequences/idempotency_records 表 | 并发编号不重复、幂等重放测试 | 是 | 是 | - | period 空值唯一性用 NULLS NOT DISTINCT；行锁防重号 |
| P0-CORE-11 | 实现导入框架和 ImportJob/ImportError | **TODO** | 文件存储方案确认 | P0-CORE-09 | apps/api/app/modules/core（import） | 允许 import_jobs/import_errors 表 | 两阶段导入、行级错误测试 | 是 | 是 | 导入文件含敏感信息需脱敏 | 上传→校验报告→确认提交闭环 |
| P0-CORE-12 | 实现附件元数据和本地/MinIO 存储抽象 | **DONE（本地适配器）/ TODO（元数据）** | ADR-010 确认 | P0-CORE-01 | apps/api/app/infrastructure/storage、alembic | 允许 attachments 表 | 路径穿越、授权访问、重复 hash、类型限制测试 | 是 | 是 | 附件内容访问控制 | StorageInterface 已冻结；attachments 元数据表补建 |
| P0-CORE-13 | 搭建 Docker Compose、Nginx、健康检查 | **DONE** | - | P0-CORE-01 | - | 无 | P0-A 证据 | - | - | - | 已在 P0-A 验收（Nginx 属 P0-B 部署细化） |
| P0-CORE-14 | 搭建 CI、质量扫描、测试覆盖率 | **DONE** | - | P0-CORE-01/02/03 | - | 无 | P0-A 证据 | - | - | - | 已在 P0-A 验收（覆盖率门禁后续细化） |

P0 退出：公司-项目-成员-角色链路跑通；任意跨项目、跨租户、供应商越权访问被拒；审计可追踪；RLS 在真实 PG 上通过隔离测试。

**供应商账号依赖说明**：供应商用户角色与 supplier_id 绑定依赖 suppliers 主体（P3-PROC-01）。P0-CORE-07 只建立供应商角色模型与数据范围机制，**不假设供应商主体已在 P0 完整存在**；供应商门户功能在 P3 供应商主数据落地后实现。

**供应商依赖（Round 3，B04 明确）**：

```text
P0（仅内部用户）:
  users.user_type = internal（CHECK 仅 internal）
  users 无 supplier_id 列、无指向 suppliers 的外键

P3（建立供应商主体后）:
  P3-PROC-01 创建 suppliers 表
  迁移 1: users 新增 supplier_id uuid NULL
  迁移 2: 添加 (tenant_id, supplier_id) 外键 → suppliers (tenant_id, id)
  迁移 3: user_type CHECK 扩展为 internal/supplier
  P3-PROC-02 启用供应商角色与供应商范围 RLS 策略
```

**Backlog 依赖 DAG（Round 3，I08）**：

```mermaid
flowchart LR
  C01[P0-CORE-01 DONE] --> C02[P0-CORE-02 DONE]
  C01 --> C03[P0-CORE-03 DONE]
  C01 --> C13[P0-CORE-13 DONE]
  C02 --> C04[P0-CORE-04 TODO]
  C04 --> C05[P0-CORE-05 TODO]
  C05 --> C06[P0-CORE-06 TODO]
  C06 --> C07[P0-CORE-07 TODO]
  C04 --> C08[P0-CORE-08 TODO]
  C06 --> C08
  C07 --> C08
  C08 --> C09[P0-CORE-09 TODO]
  C02 --> C10[P0-CORE-10 TODO]
  C09 --> C11[P0-CORE-11 TODO]
  C01 --> C12[P0-CORE-12 TODO 元数据]
  C14[P0-CORE-14 DONE]
```

DAG 检查结论：**无循环依赖**；CORE-08（RLS）依赖 CORE-04/06/07 三支；CORE-12 仅依赖 CORE-01（元数据表 + 已冻结 StorageInterface）；P0 内部无供应商任务依赖（供应商在 P3）。

**P0-B 实施顺序建议**：CORE-04 → CORE-05 → CORE-06 → CORE-07 → CORE-08（RLS 需在 04/06/07 全部完成后实施）→ CORE-09 → CORE-10 → CORE-11 → CORE-12（元数据）。

## 2. P1 进度管理（4 周）

| Task ID | 任务 | 输入条件 | 依赖 | 允许修改范围 | 测试与验收 |
|---|---|---|---|---|---|
| P1-PRG-01 | 实现 WBS 层级、编码、责任人 | P0 完成 | P0-CORE-06 | progress | 层级循环、编码唯一、成员授权测试 |
| P1-PRG-02 | 实现 Task 和 TaskLink | WBS 可用 | P1-PRG-01 | progress | FS/SS/FF/SF、lag、自环校验 |
| P1-PRG-03 | 实现工作日历 | 日历规则确认 | P1-PRG-02 | progress/core 字典 | 节假日、周末、夜班边界测试 |
| P1-PRG-04 | 实现 CPM 纯函数领域服务 | CPM 规范确认 | P1-PRG-02/03 | progress/domain | 9 类算法数据集和性能基准 |
| P1-PRG-05 | 实现排程 API 和版本状态 | CPM 服务完成 | P1-PRG-04 | progress API | 循环依赖返回 422 和环路径 |
| P1-PRG-06 | 实现 PlanBaseline 和快照 | 排程通过 | P1-PRG-05 | progress | 冻结后不可修改，版本可追溯 |
| P1-PRG-07 | 实现 Look-ahead 和 WeeklyCommit | 基线存在 | P1-PRG-06 | progress | 周承诺、受阻原因、历史不可覆盖 |
| P1-PRG-08 | 实现 ProgressReport | 任务/WBS 存在 | P1-PRG-01 | progress | 百分比/工程量填报、导入测试 |
| P1-PRG-09 | 实现 PPC 统计 | 周承诺数据完成 | P1-PRG-07 | progress/report | 分母分子规则和取消任务测试 |
| P1-PRG-10 | 实现 Crew/Workforce 和 ResourceDemand | 资源模板确认 | P1-PRG-05 | progress | 日/周需求、人工调整、版本测试 |
| P1-PRG-11 | 甘特图组件 spike 和落地 | ADR-008 确认 | P1-PRG-06 | web/progress | 200/1000 工序渲染性能记录 |
| P1-PRG-12 | 进度驾驶舱和 ECharts 曲线 | 进度数据可用 | P1-PRG-09/10 | web/progress | 基线/实际/周计划可视化验收 |

P1 退出：200 工序 CPM 正确；Last Planner 周会闭环；PPC 自动统计；资源需求可驱动采购。

## 3. P2 成本管理（5 周）

| Task ID | 任务 | 输入条件 | 依赖 | 允许修改范围 | 测试与验收 |
|---|---|---|---|---|---|
| P2-COST-01 | 实现 CostCategory 科目树 | 科目口径确认 | P0 | cost | 层级、停用、权限测试 |
| P2-COST-02 | 实现 NormItem/NormPrice 和 Excel 导入 | 导入框架完成 | P0-CORE-11 | cost | 行级错误、价格版本测试 |
| P2-COST-03 | 实现 BoqItem/BoqLink | WBS 可用 | P1-PRG-01 | cost | 五栏表、分摊合计 100% 校验 |
| P2-COST-04 | 实现 Budget 和预算版本 | 清单可用 | P2-COST-03 | cost | WBS×期间×科目、变更版本测试 |
| P2-COST-05 | 实现 ActualCost 幂等归集接口 | 归集规则确认 | P2-COST-01 | cost | 来源唯一键、重放、Decimal 测试 |
| P2-COST-06 | 实现冲正和期间状态 | 事实表完成 | P2-COST-05 | cost/core | 负数冲正、关账限制测试 |
| P2-COST-07 | 实现人工、材料、台班、分包、报销适配器 | 来源单据规则确认 | P2-COST-05 | cost | 五类来源归集矩阵测试 |
| P2-COST-08 | 实现 EVM 物化和重算版本 | 预算/进度/成本可用 | P1-PRG-08/P2-COST-05 | cost | 手工算值误差 ≤0.01 |
| P2-COST-09 | 实现现金流计划和付款记录 | 合同基础字段确认 | P2-COST-04 | cost | 计划/实际、资金曲线测试 |
| P2-COST-10 | 实现 ChangeOrder 审批和影响评估 | 审批机制确认 | P2-COST-04/P1-PRG-06 | cost/progress | 成本/工期影响、基线新版本测试 |
| P2-COST-11 | 实现 SubContract 台账 | 分包口径确认 | P2-COST-01 | cost/procurement 边界 | 合同、保留金、计量规则测试 |
| P2-COST-12 | 月结任务和失败恢复 | 队列框架确认 | ADR-009 | worker/cost | 幂等重跑、失败恢复、预警测试 |
| P2-COST-13 | 成本驾驶舱和报表 | EVM 数据完成 | P2-COST-08 | web/cost | S 曲线、SPI/CPI、TCPI 展示 |

P2 退出：月结自动完成；成本事实不可变；EVM 与手工账一致；变更可保留前后版本。

## 4. P3 采购与物料（7 周，MVP 终点）

| Task ID | 任务 | 输入条件 | 依赖 | 允许修改范围 | 测试与验收 |
|---|---|---|---|---|---|
| P3-PROC-01 | 实现 Supplier 主数据和资质附件 | P0 附件可用 | P0-CORE-12 | procurement | 黑白名单、敏感信息授权测试 |
| P3-MAT-01 | 实现 Material、单位换算、标准损耗 | 物料分类确认 | P0 | material | 换算精度、唯一编码测试 |
| P3-MAT-02 | 实现 Warehouse 和库位/批次基础 | 仓库组织确认 | P3-MAT-01 | material | 公司仓/项目仓权限测试 |
| P3-PROC-02 | 实现采购缺口算法 | ResourceDemand 可用 | P1-PRG-10/P3-MAT-02 | procurement/material | 库存、在途、安全库存公式测试 |
| P3-PROC-03 | 实现 PurchaseReq 和需求行 | 缺口结果可用 | P3-PROC-02 | procurement | 自动/手工来源、审批测试 |
| P3-PROC-04 | 实现 Inquiry/Quote/Award | 供应商可用 | P3-PROC-01/03 | procurement | 报价截止、定标、供应商门户测试 |
| P3-PROC-05 | 实现 PurchaseContract | 定标完成 | P3-PROC-04 | procurement | 金额、保留金、履约节点测试 |
| P3-PROC-06 | 实现 PurchaseOrder/PoLine | 合同或直接采购确认 | P3-PROC-05 | procurement | 状态机、预算校验、审批测试 |
| P3-LOG-01 | 实现 DeliveryBooking/YardSlot | 订单已审批 | P3-PROC-06 | logistics | 预约冲突、放行状态测试 |
| P3-PROC-07 | 实现 GoodsReceipt/GrLine | 到货预约 | P3-LOG-01 | procurement | 分批、合格/不合格、退货测试 |
| P3-MAT-03 | 实现 StockBatch 和 StockMove 入库 | 收货合格行 | P3-PROC-07 | material | 事务、余额、流水一致性测试 |
| P3-MAT-04 | 实现领料审批、出库、退库 | 批次库存可用 | P3-MAT-03 | material | 行锁、负库存、FEFO、并发测试 |
| P3-MAT-05 | 实现盘点、冻结、报损、冲正 | 库存事务稳定 | P3-MAT-04 | material | 调整审批、流水可追溯测试 |
| P3-MAT-07 | 实现 StockTransfer 调拨模型（Round 8） | 调拨审批规则确认（跨项目调拨 OPEN 决策） | P3-MAT-04 | material、alembic | 新增 stock_transfers + stock_transfer_lines + stock_transfer_executions；执行记录无流水 ID（消除循环引用）；流水单向引用执行记录；DEFERRABLE 约束触发器提交时校验一出一入；目标批次自动创建；并发/死锁/TOCTOU 防护；调拨不产生成本（04 §6.6.4/§6.6.5） |
| P3-MAT-08 | 实现仓库/采购/领料/库存归属触发器（Round 5） | 归属规则冻结 | P3-MAT-02/03/04、P3-PROC-06 | material/procurement、alembic | fn_check_batch_project / fn_check_po_warehouse / fn_check_issue_line / fn_check_move_project；跨租户/跨项目引用拒绝测试（04 §6.6.5） |
| P3-COST-01 | 接入材料出库成本事件 | StockMove 过账 | P3-MAT-04/P2-COST-05 | material/cost | 幂等归集和冲正 E2E |
| P3-PROC-08 | 实现 Settlement 三单匹配 | 合同/订单/收货完成 | P3-PROC-07 | procurement | 差异、发票字段、对账测试 |
| P3-PROC-09 | 实现 PaymentRequest 并接现金流 | 对账完成 | P3-PROC-08/P2-COST-09 | procurement/cost | 付款申请、审批、付款记录测试 |
| P3-MAT-06 | 实现 WasteReport 损耗分析 | 领料和理论用量可用 | P3-MAT-04 | material | 超耗预警、阈值测试 |
| P3-E2E-01 | 全链路 E2E 和单据追溯 | 上述功能完成 | 全部 P3 | 全模块 | 缺口→询价→订单→入库→领料→成本→EVM；含调拨与归属触发器场景 |

P3 退出：完整业务闭环可演示，同一单据链可从驾驶舱指标追溯到来源。

## 5. P4 后勤管理（4 周）

| Task ID | 任务 | 输入条件 | 依赖 | 测试与验收 |
|---|---|---|---|---|
| P4-LOG-01 | 实现 Plant 主数据和状态 | 机械分类确认 | P0 | 自有/租赁、状态、授权测试 |
| P4-LOG-02 | 实现 PlantHour 台班和油耗 | Plant 可用、任务可挂接 | P4-LOG-01/P1 | 台班金额、反过账测试 |
| P4-COST-01 | 台班事件接入成本归集 | PlantHour posted | P4-LOG-02/P2 | 自动计成本、幂等测试 |
| P4-LOG-03 | 完善到货预约和堆场看板 | P3 预约基础 | P3-LOG-01 | 冲突看板、门禁放行 E2E |
| P4-LOG-04 | 实现 Camp/Room/Occupancy | 营地容量规则确认 | P0 | 入住/退房、容量、水电费测试 |
| P4-LOG-05 | 实现 SiteWorker 实名制和证书预警 | 隐私方案确认 | P0 | 证件加密、到期预警测试 |
| P4-LOG-06 | 实现 SiteWorkerDaily 考勤 | 人员台账 | P4-LOG-05 | 每日唯一、考勤汇总测试 |
| P4-LOG-07 | 实现 SiteDiary 和附件 | 附件服务可用 | P0-CORE-12 | 每日唯一、照片、移动端 H5 测试 |
| P4-WEB-01 | H5 响应式改造日志/周计划/收货 | 核心页面稳定 | P1/P3/P4 | 手机浏览器 E2E |

## 6. P5 增强（按需立项）

| Task ID | 任务 | 前置 | 验收 |
|---|---|---|---|
| P5-BIM-01 | BIM/xeokit 独立查看器 Spike | P3 后 | License、部署隔离、性能结论 |
| P5-RPT-01 | 报表中心深化、Excel/PDF 模板 | P3/P4 | 报表口径与数据字典一致 |
| P5-NOTI-01 | 微信/钉钉/邮件通知集成 | 通知抽象完成 | 订阅、重试、失败告警 |
| P5-FX-01 | 多币种和汇率版本 | 财务需求确认 | 汇率历史、本位币重算测试 |
| P5-PGM-01 | 项目群资源冲突/跨项目 CPM | 项目群需求确认 | 单项目排程不受影响 |

## 6A. Round 13 设计修订的实施约束（仅文档，不改变任务状态）

以下为 R13 设计闭合后，P0-B/P2/P3 实施期必须落实的数据库动作（全部 NOT TESTED，待真实 PostgreSQL 验证）：

| 约束 ID | 关联任务 | 实施动作 | 来源缺陷 |
|---|---|---|---|
| R13-C01 | P0-CORE-09 | outbox_events 建表迁移中创建 `fn_set_outbox_updated_at` + `trg_outbox_set_updated_at`（BEFORE UPDATE，先于状态机触发器按名字序执行）；Worker 四条 SQL 不得出现 updated_at；cp_worker 列级 GRANT 仅 6 列（status/retry_count/available_at/last_error/claim_token/lease_until） | R13-B01 |
| R13-C02 | P0-CORE-09 | `fn_check_outbox_status_update` 按 **R14 版**实现（R13 的 now() 已被 R14-B01 取代）：租约/可用时间比较一律 `clock_timestamp()`，领取校验 lease_until>clock_timestamp()、首次领取/过期重领前置状态；失败/终态分支独立校验 OLD.claim_token 非空且 OLD.lease_until 真实未过期；终态后拒绝任何 UPDATE；四条 Worker SQL 的 WHERE 谓词同口径 | R13-B01 / R14-B01 |
| R13-C03 | P0-CORE-08 | 调拨三表 10 条 policy 全部显式 TO（读：cp_app,cp_audit_ro；写：cp_app）；三表 REVOKE ALL FROM PUBLIC/cp_worker/cp_audit_ro；stock_transfers GRANT SELECT,INSERT,UPDATE,DELETE TO cp_app（DELETE 由 RLS 收敛）；验收角色成员关系中不得存在 GRANT cp_app TO cp_worker | R13-I01 |
| R13-C04 | P3-MAT-07/MAT-08 | 若 PD-15 决策为 stock_moves/stock_batches 启用 RLS，则 fn_check_move_project / fn_check_execution_completion / fn_check_transfer_pair_complete 同步改为受控 SECURITY DEFINER（owner=cp_migration、SET search_path=public、REVOKE PUBLIC EXECUTE、仅结构化不变量校验，不承担授权判断） | R13-I01 / PD-15 |
| R13-C05 | P2-COST-06 | 迁移中显式创建 `actual_costs UNIQUE (tenant_id, id)`（单列 PK 不能作为复合 FK 目标），否则 reversal_of_id 自引用 FK 与 request_line 两条复合 FK 的 DDL 失败 | R13 FK U-01 |
| R13-C06 | P2-COST-06 | fn_check_reversal_line_alignment 按 **R14 版**实现（R13 版的 UPDATE 早返回与 WHEN 过滤已被 R14-B05 取代）：按共享 idempotency_key 定位 request_line（禁止按 (request_id, original_fact_id) SELECT INTO）；PD-14 决策前不得创建 UNIQUE(tenant_id, request_id, original_fact_id)；并发按原事实 id 升序 FOR UPDATE + ON CONFLICT DO NOTHING + 幂等读回 | R13-B05 / R14-B05 / PD-14 |

## 6B. Round 14 设计修订的实施约束（仅文档，不改变任务状态）

以下为 R14 闭合后实施期必须落实的数据库动作（全部 NOT TESTED，待真实 PostgreSQL 16 验证）：

| 约束 ID | 关联任务 | 实施动作 | 来源缺陷 |
|---|---|---|---|
| R14-C01 | P0-CORE-09 | 全部租约/available_at 判断使用 `clock_timestamp()`，禁止 now()/transaction_timestamp() 出现在租约路径；`fn_set_outbox_updated_at` 同步用 clock_timestamp()；保留 now() 仅用于 created_at 列默认值；新增"等待行锁期间租约过期"并发测试（见 T-288 等） | R14-B01 |
| R14-C02 | P0-CORE-08 | 创建 SECURITY DEFINER 函数 `fn_transfer_has_completed_execution(uuid,uuid)`：owner=cp_migration、SET search_path=public、REVOKE PUBLIC/cp_worker/cp_audit_ro/cp_admin EXECUTE、仅 GRANT EXECUTE TO cp_app；**R15-I02 版**必须校验调用者 `fn_current_tenant_id()` 与 p_tenant_id 一致、且调用者为调拨参与方或公司管理员，任一不满足返回 TRUE（fail-closed）；**R16 起上下文来自 `security.app_contexts`，不读 app.* GUC**；只返回布尔；stock_transfers_delete 调用该函数，不得内联回引 executions 表；实施期用真实 PG 验证 delete↔ste_select 不再 infinite recursion，以及跨租户/无权项目探测只得到常量 TRUE | R14-I01 / R15-I02 / R16-I01 |
| R14-C03 | P0-CORE-08 | `fn_check_stl_immutable` 按 R14 状态化版实现：全状态冻结 tenant_id/transfer_id/idempotency_key；executed 行冻结 source_batch_id/target_batch_id/material_id/quantity/status；cancelled 整行冻结；status 仅 pending→executed/cancelled 单向 | R14-I02 |
| R14-C04 | P0-CORE-08 | 新建并注册 `fn_check_transfer_header_freeze` + `trg_transfer_header_freeze`：tenant_id/transfer_number 全状态不可变；**R15-I01 版**端点变更只允许 draft→draft、无任何执行记录、调用者同时具备 OLD/NEW 两端项目范围（或公司管理员），并校验项目仓-项目归属；离开 draft 后两端 project_id/warehouse_id 冻结；终态整行冻结；状态机 draft→approved→executed、非终态→cancelled；取消/置 executed 增加执行事实边界；实施期真实验证 U1 第三项目改写被拒 | R14-I02 / R15-I01 |
| R14-C05 | P0-CORE-08 | `fn_check_execution_status` 按 R14 版区分 TG_OP：INSERT 必须 status='pending' 且四关联列非空，禁止直插 completed/cancelled；UPDATE 冻结 tenant_id/transfer_id/transfer_line_id/idempotency_key，终态整行冻结，仅允许 pending→completed/cancelled | R14-I02 |
| R14-C06 | P2-COST-06 | request_line 列级授权：`REVOKE ALL FROM PUBLIC/cp_worker/cp_audit_ro`，cp_app 仅 `GRANT SELECT,INSERT` + `GRANT UPDATE (reversal_fact_id, status)`，不授 DELETE；触发器去掉 WHEN 过滤，关键关联列任何 UPDATE 不可变、reversal_fact_id 一次性回填；**R15-B05 增加 `fn_check_reversal_line_status`**：pending→completed 需 fact；pending→cancelled/failed 需无 fact；终态冻结；已回填 fact 的取消 fail-closed（PD-18 OPEN） | R14-B05 / R15-B05 |
| R14-C07 | P2-COST-06 | 幂等读回实现 9 参数逐项比对（request_id/line_no/original_fact_id/project_id/amount/qty/idempotency_key/reversal_request_id/reversal_of_id），同键不同参返回冲突语义、不静默返回旧 fact、不覆盖既有行 | R14-B05 |

## 6C. Round 15 设计修订的实施约束（仅文档，不改变任务状态）

以下为 R15 闭合后实施期必须落实的数据库动作（全部 NOT TESTED，待真实 PostgreSQL 16 验证）：

| 约束 ID | 关联任务 | 实施动作 | 来源缺陷 |
|---|---|---|---|
| R15-C01 | P0-CORE-08 | 调拨表头端点变更授权：`fn_check_transfer_header_freeze` 在 OLD/NEW 任一 project/warehouse 变化时，要求 OLD.status=NEW.status='draft'、无任何 execution、调用者具备 OLD/NEW 双端项目范围（或公司管理员）、项目仓属于对应项目；拒绝 U1 把 P1→P2 改成 P1→P3、P2→P1 等路径。RLS UPDATE 的 OR 仅保留"参与方行可见/状态推进"，不得再声称其可证明双端授权 | R15-I01 |
| R15-C02 | P0-CORE-08 | `fn_transfer_has_completed_execution` 按 R15-I02 版安装：plpgsql、SECURITY DEFINER、owner=cp_migration、SET search_path=public；校验 `fn_current_tenant_id()=p_tenant_id`；校验调用者为 source/target 参与方或已验证公司管理员；无权/无上下文返回 TRUE（fail-closed）；仅 cp_app EXECUTE；不得依赖 BYPASSRLS 扩大 cp_app。**R16 起上下文来源改为 `security.app_contexts` token（见 R16-C01），不得再读 app.* GUC** | R15-I02 / R16-I01 |
| R15-C03 | P3-MAT-07 | `fn_check_stl_immutable` 按 R15-I03 版：BEFORE INSERT OR UPDATE；INSERT 必须 pending 且表头必须 draft；状态迁移语句不得同时修改 business 字段；executed/cancelled 终行业务字段整行冻结 | R15-I03 |
| R15-C04 | P3-MAT-07 | 新增 `fn_check_stl_execution_consistency` + `trg_stl_execution_consistency_reg`（AFTER INSERT OR UPDATE ON stock_transfer_lines，DEFERRABLE INITIALLY DEFERRED）：pending 明细零 execution/流水；executed 明细恰好一条 completed execution + 一出一入 + target_batch 非空；cancelled 明细零流水 | R15-I03 |
| R15-C05 | P3-MAT-07 | 扩展 T7 `fn_check_execution_completion`：completed execution 必须对应 executed 明细，且 out/in 的 batch/material/quantity/project 与明细及表头最终值一致；`fn_check_move_project` 要求 execution=pending 且 line=pending；`fn_check_execution_status` INSERT 要求 line=pending 且 transfer=approved；新增部分唯一索引 `uq_ste_completed_per_line` | R15-I03 |
| R15-C06 | P3-MAT-07 | 表头状态边界：存在已执行明细/已完成执行/流水时禁止取消；存在 pending 明细或无 executed 明细时禁止置 executed；表头 executed 推进时机（全部明细终态）作为 fail-closed，PD-17 OPEN | R15-I03 / PD-17 |
| R15-C07 | P2-COST-06 | 幂等读回按 R15-B05 完整 SQL 实现：显式绑定本次 request_id/line_no/original_fact_id/project_id/amount/qty/idempotency_key/reversal_request_id/reversal_of_id，读取 line.reversal_amount/reversal_qty 与 fact 全字段，逐项布尔判定；无 line→按插入结果，有 line 无 fact→fail-closed，九参数全等→200，任一不等→409；并发唯一性仅由 UNIQUE 承担 | R15-B05 |
| R15-C08 | P2-COST-06 | 新增 `fn_check_reversal_line_status` + `trg_reversal_line_status`（BEFORE INSERT OR UPDATE）：pending→completed 需 fact；pending→cancelled/failed 需无 fact；终态冻结；已回填 fact 的取消 fail-closed（PD-18 OPEN） | R15-B05 |
| R15-C09 | P0-CORE-08 | 跨项目调拨执行授权：`fn_check_execution_status` INSERT 在 source_project_id≠target_project_id 时，要求调用者同时具备两端项目范围或公司管理员；单侧成员可发起/查看/状态推进，但不能独立执行跨项目调拨（防止发起→自行审批→自行执行）；审批层级 PD-11 与单侧执行 PD-19 继续 OPEN | R15-I01 / R15-I03 |

## 6D. Round 16 设计修订的实施约束（仅文档，不改变任务状态）

以下为 R16 闭合后实施期必须落实的数据库动作（全部 NOT TESTED，待真实 PostgreSQL 16 验证）：

| 约束 ID | 关联任务 | 实施动作 | 来源缺陷 |
|---|---|---|---|
| R16-C01 | P0-CORE-08 | 新建 `security` schema、`CREATE EXTENSION pgcrypto SCHEMA security`、`security.app_context_secrets`、`security.app_contexts`、索引 `ix_app_contexts_backend` / `ix_app_contexts_expiry`；安装 `public.fn_context_open / fn_context_close / fn_current_tenant_id / fn_current_user_id / fn_current_project_scope / fn_is_company_admin / fn_current_supplier_id` 与私有 `security.fn_context_token / fn_current_context`；GRANT/REVOKE 严格按 04 §5.3.4；引导密钥由 secret manager 注入，禁止写入 GUC/业务表；连接池使用 session/transaction 模式 | R16-I01 |
| R16-C02 | P0-CORE-08 | 把所有 RLS policy 与 SECURITY DEFINER 业务函数中的 `current_setting('app.tenant_id'/'app.project_scope'/'app.role_scope'/'app.supplier_id')` 替换为已验证上下文辅助函数；`app.context_token` 是唯一上下文 GUC；直接 SET 其他 app.* 不产生授权效果 | R16-I01 |
| R16-C03 | P2-COST-06 | 扩展 `fn_check_reversal_line_alignment`：fact INSERT 要求 line 存在、pending、指针为空、项目/请求/原事实/幂等键一致、金额/数量 ABS 一致；line 回填时同样校验项目/方向/金额/数量；已生成 fact 后禁止改 line 金额/数量 | R16-B01 / R16-B02 |
| R16-C04 | P2-COST-06 | 扩展 `fn_check_reversal_line_status`：pending→completed 同一语句禁止修改 reversal_amount/reversal_qty；保留终态冻结与 cancelled/failed 无指针规则 | R16-B02 |
| R16-C05 | P2-COST-06 | 新增 `fn_check_reversal_closure` + `trg_reversal_line_closure` / `trg_reversal_fact_closure_insert` / `trg_reversal_fact_closure_update`（AFTER INSERT OR UPDATE，DEFERRABLE INITIALLY DEFERRED）：COMMIT 时重新读取持久化 line+fact，验证双向存在、completed、指针、四层字段与金额/数量 | R16-B01 / R16-B02 |
| R16-C06 | P2-COST-06 | 新增 line 表 CHECK `chk_reversal_line_amount_positive` / `chk_reversal_line_qty_positive`（>0）；保留 actual_costs 的 `chk_actual_costs_amount_sign`（reversal≤0） | R16-B02 |
| R16-C07 | P2-COST-06 | 按 R16-B03 实现读回 SQL：绑定本次全部输入，读取 line/fact/request/original，输出 16 项布尔 + `is_idempotent_success`；任一为假 409，不覆盖、不静默返回；并发唯一性仅由 UNIQUE 承担 | R16-B01 / R16-B02 / R16-B03 |
| R16-C08 | P2-COST-06 | 实施验收必须覆盖 T-404~T-448；真实 PG 未执行前统一 NOT TESTED，不得用静态 SQL 复核冒充 PASS | R16-I01 / R16-B01 / R16-B02 / R16-B03 |

## 7. 任务管理规则

1. 每个任务必须包含自动化测试，不允许只靠手工点验。
2. 允许修改范围外的文件时，先更新设计文档并说明原因。
3. 数据库变更必须和任务 ID 绑定到 Alembic 迁移。
4. API 变更必须同步 OpenAPI、前端类型和测试。
5. 阶段退出条件未满足时，不进入下一阶段开发。

## 8. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | P0 任务增加状态列；P0-CORE-01/02/03/13/14 标 DONE 并引用 P0-A；P0-CORE-04~12 补充前置/依赖/迁移边界/RLS/敏感数据/验收；CORE-08 依赖扩展为 04+06+07；供应商账号 P0/P3 依赖明确 | ISSUE-05/06 | ACCEPTED（P0-A PASS 事实）；PROPOSAL（实施顺序建议） |
| 2026-12-06 | P0-B Design Review Round 3 | P0-CORE-04/06/07 验收更新（P0 仅 internal 用户、project_id 生成列、任职历史、原子权限点、期间权限拆分）；供应商 P0→P3 三步迁移依赖明确（B04）；新增 Backlog 依赖 DAG（I08，无循环） | R3-B04；R3-I08 | ACCEPTED（依赖关系明确） |
| 2026-12-07 | P0-B Design Review Round 16 | 新增 R16-C01~C08：受保护上下文登记/token、RLS helper 替换、四层双向闭合、金额数量 ABS、延迟闭合触发器、16 项幂等读回；全部 NOT TESTED；PD-06/11/12/13/14/15/16/17/18/19 保持 OPEN | R16-I01 / R16-B01 / R16-B02 / R16-B03 | PROPOSAL（待负责人审查） |
