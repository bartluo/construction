# 工程建设项目管理系统 · 详细方案（PRD + 架构）

> 版本 v0.1 · 2026-11-30 · 阶段定位：**PRD → Arch**（本阶段交付方案，不写代码）
> 目标读者：开发实施、需求确认

---

## 1. 背景与目标

为工程建设场景开发一套项目管理系统，侧重五大域：**进度、成本、采购、后勤、物料管理**。

### 选型结论（基于 GitHub 调研）

| 候选 | 结论 |
|---|---|
| OpenConstructionERP（AGPL，1.5k⭐） | **不采用其代码**（AGPL 传染 + TS/Python 异构栈），但其 194 模块拆分 + china_pack（GB 50500/定额/增值税）作为**设计对标蓝本** |
| OpenProject / Redmine / DooTask | 通用任务协作，无行业模型，仅作交互参考 |
| Rebuild / ERPNext | 低代码/通用 ERP，行业形态差距大，仅作备选底座 |

**决策：自建**。技术栈对齐既有资产（FastAPI + Next.js + PostgreSQL + Redis + Docker + pnpm），许可干净（MIT），功能按五大域裁剪，进度采用 Last Planner 体系，成本采用 GB 50500 清单计价 + 定额单价库。

### 产品定位（MVP）

单企业（施工方视角）多项目管理系统：Web 端管理 + 项目驾驶舱。
- 管到"公司 → 项目群 → 项目 → WBS"四级
- 数据主线一条：**进度需求 → 资源需求曲线 → 采购 → 收货入库 → 领料/台班 → 成本归集 → EVM 对比**

---

## 2. 功能范围（五大域 + 裁剪）

### 2.1 进度域

| 功能 | 说明 | 阶段 |
|---|---|---|
| WBS / 工作包 | 项目分解到工序级，层级预算/进度容器 | P1 |
| 任务与 CPM 排程 | 工序逻辑关系（FS/SS/FF/SF + lag）、关键路径自动计算 | P1 |
| 计划基线 | 计划版本冻结，实际 vs 基线对比 | P1 |
| Last Planner 周计划 | 周计划 → 下周 look-ahead → 任务承诺（承诺/完成/受阻+原因码）→ PPC 计划完成率 | P1 |
| 进度采集 | 按工作包填报百分比/完成量（期间口径），支持 Excel 导入 | P1 |
| 资源需求曲线 | 人力/机械/材料 按工序时间窗口生成 S 形需求曲线（驱动采购） | P1 |
| 4D 挂接（可选） | 工序 ↔ 清单项目/模型元素映射，暂缓 | 不做 |

### 2.2 成本域

| 功能 | 说明 | 阶段 |
|---|---|---|
| 定额/单价库 | 子目构成（人工工日/材料/台班）× 单价，支持地区/时间调整系数；Excel 批量导入 | P2 |
| 清单计价（GB 50500） | 五栏表：项目编码/名称/特征/单位/工程量/综合单价，汇总滚算 | P2 |
| 目标成本（预算） | 预算挂 WBS 节点 × 期间，含预留金/应急费 | P2 |
| 实际成本归集 | 自动归集：人工工时、材料出库、机械台班、分包计量、费用报销 → 按科目（人材机管测）汇总到 WBS | P2 |
| EVM | PV/EV/AC、SPI/CPI、S 曲线、TCPI，按 WBS+期间 | P2 |
| 现金流 | 收付款计划（合同/进度款节点）vs 实际，资金曲线 | P2 |
| 变更签证 | 变更单 → 成本/工期影响评估 → 审批 → 基线调整 | P2 |
| 投标报价（可选） | 复用清单+单价库，暂缓 | 不做 |

### 2.3 采购域

| 功能 | 说明 | 阶段 |
|---|---|---|
| 供应商 | 主数据：资质证照、银行、评级、黑/白名单 | P3 |
| 需求计划 | 自动：来自进度资源需求曲线（材料缺口）；手工：临时需求 | P3 |
| 询价/招标 | 邀请报价 → 报价单 → 技术/商务评分 → 定标记录（简易流程，非完整招投标法流程） | P3 |
| 采购合同 | 合同台账：金额、履约节点、保留金 | P3 |
| 订单-收货 | PO → 到货验收单（合格/不合格/退货）→ 入库 | P3 |
| 结算 | 三单匹配（合同/订单、收货单、发票），对账单，付款申请 → 对接成本域"分包/采购"科目 | P3 |

### 2.4 物料域

| 功能 | 说明 | 阶段 |
|---|---|---|
| 物料主数据 | 规格型号、计量单位换算、预算价、**标准损耗率** | P4 |
| 仓库 | 公司仓 + 项目仓，批次/库位（库位可简化） | P4 |
| 收发存 | 入库（采购收货/退货/盘盈）、出库（领料按 WBS/任务、退库、盘亏、报损） | P4 |
| 库存台账 | 批次级流水，当前可用量、冻结量 | P4 |
| 损耗分析 | 理论用量（清单工程量×损耗率）vs 实际领用，超耗预警 | P4 |

### 2.5 后勤域

| 功能 | 说明 | 阶段 |
|---|---|---|
| 机械台账 | 自有/租赁：型号、台班费、状态、维保计划 | P5 |
| 台班记录 | 每日使用（工序挂接、台班数、油耗），自动计成本 | P5 |
| 到货预约 | 车辆/司机、到货时间、卸货区/堆场占用看板、门禁放行 | P5 |
| 营地/宿舍 | 房型容量、入住登记、人数与水电费 | P5 |
| 进场人员 | 实名制登记（证件、工种、证书有效期、体检） | P5 |
| 施工日志 | 天气/人员/机械/完成量/安全事件，每日必填+拍照 | P5 |

### 2.6 平台层

- 多项目组织、RBAC（角色见 §4）、操作审计、Excel 导入导出、消息通知（站内+邮件）
- 驾驶舱：项目级 KPI（进度偏差、成本偏差、资金、物资、安全）

---

## 3. 数据主线（业务闭环）

```
立项 → WBS/工序排程(CPM, 基线)
        ├→ 资源需求曲线(人/机/材 × 时间)
        │      └→ 采购需求计划 → 询价/定标 → 合同/订单
        │              └→ 到货预约(后勤) → 验收 → 入库(物料)
        │                        └→ 领料(按WBS) / 机械台班(后勤)
        └→ 周计划(Last Planner, PPC) → 进度采集(百分比/完成量)
                 │
                 ↓
        实际成本归集(人材机管测, 按WBS+期间)
                 ↓
        EVM(PV/EV/AC, S曲线) + 现金流 + 变更签证(调基线)
                 ↓
        驾驶舱/报表
```

---

## 4. 角色与权限（RBAC）

| 角色 | 范围 | 关键权限 |
|---|---|---|
| 系统管理员 | 公司 | 组织、用户、角色、单价库维护 |
| 公司管理层 | 公司 | 全部项目驾驶舱、预算审批 |
| 项目总工/技术负责人 | 项目 | WBS/进度/变更签证 |
| 计划员 | 项目 | 排程、周计划、进度采集 |
| 造价员/成本员 | 项目 | 预算、实际成本、EVM、结算 |
| 采购员 | 公司 | 供应商、询价、订单、收货 |
| 仓库管理员 | 项目 | 收发存、盘点 |
| 机械员 | 项目 | 机械台账、台班 |
| 资料员/安全员 | 项目 | 日志、人员、证照 |
| 供应商用户（外部） | 供应商 | 报价、订单确认、对账（门户） |

数据隔离：公司级租户 → 项目级资源隔离（`project_id` 外键 + 行级策略），跨项目仅管理层/公司级角色可见。

---

## 5. 领域模型（核心实体，~35 张表）

### 5.1 基础
- `Company`（租户）、`User`、`Role`、`Project`（含组织形态/地点/工期/合同额）
- `ProjectTeam`（成员+角色）、`AuditLog`、`Notice`

### 5.2 进度
- `Wbs`（层级节点：code、名称、type=phase/workpackage、起止、责任人）
- `Task`（工序：所属 WBS、工期、逻辑前驱 JSON 或独立关系表 `TaskLink`（rel=FS/SS/FF/SF、lag））
- `PlanBaseline`（版本快照：task_id、plan_start、plan_end、plan_qty）
- `WeeklyCommit`（Last Planner：week、task_id、committer、status=promised/done/blocked、block_code、reason）
- `ProgressReport`（task/wbs × period：pct、qty、报告人、日期）
- `ResourceDemand`（task × resource_type × 日/周：需求量；生成自工序+定额，可人工调整）
- `Crew/Workforce`、`Plant`（机械主数据，与后勤域共用）

### 5.3 成本
- `CostCategory`（人材机管测科目树）
- `UnitPriceLib`：`NormItem`（子目：人工/材料/台班含量）+ `NormPrice`（期间/地区单价）+ 调整系数
- `BoqItem`（清单项：编码、名称、特征描述、单位、工程量、综合单价、合价；`BoqLink` 挂 WBS）
- `Budget`（wbs × period × category：目标成本）
- `ActualCost`（归集事实表：source_type=receipt/issue/plant_hour/sub_contract/expense、source_id、wbs、period、amount、qty —— 只增不改，冲红用负数）
- `EarnedValue`（wbs × period 物化表：PV/EV/AC，由 Budget+Progress+ActualCost 计算）
- `CashFlowPlan`（收付款节点）vs `PaymentRecord`（实际）
- `ChangeOrder`（变更签证：类型、成本影响、工期影响、审批状态、关联 Boq/Budget）
- `SubContract`（分包合同台账：计量请款、保留金）

### 5.4 采购
- `Supplier`（+证照附件+评级+状态）
- `PurchaseReq`（需求：来源=auto/manual、物料、数量、需求日期）
- `Inquiry` / `InquiryQuote`（报价明细）/ `AwardRecord`（定标）
- `PurchaseContract`、`PurchaseOrder` / `PoLine`
- `GoodsReceipt` / `GrLine`（验收：合格数量、不合格处置）
- `Settlement`（对账单：匹配合同/PO/收货/发票，差额记录）、`PaymentRequest`

### 5.5 物料
- `Material`（+单位换算+标准损耗率+预算价）
- `Warehouse`（company/site 类型、所属项目）
- `StockBatch`（仓×物料×批次：数量、冻结）+ `StockMove`（流水：in/out/adjust、关联单号、WBS）
- `MaterialIssue`（领料单：WBS/task、数量、经手人）
- `WasteReport`（理论 vs 实际，超耗率）

### 5.6 后勤
- `Plant`（机械：自有/租赁、台班费率、状态）、`PlantHour`（台班：date、task、台班数、油耗、费用）
- `DeliveryBooking`（车辆/司机、预约时间、堆场/卸货区、状态=待放/已放/已卸）
- `YardSlot`（堆场区域）、`Camp` / `CampRoom` / `Occupancy`
- `SiteWorker`（实名：证件、工种、证书到期、进场/退场）、`SiteWorkerDaily`（考勤）
- `SiteDiary`（日志：天气、人数、机械台班、完成内容、安全、附件）

> 设计原则：**事实表只增不改**（成本归集、库存流水、台班）；**物化视图**用于 EVM/损耗报表；**JSONB** 存灵活扩展属性（证照、特征描述）。

---

## 6. 关键业务流（流程级描述，非代码）

1. **排程**：WBS 定级 → 工序挂逻辑关系 → 资源/定额加载需求 → CPM 算关键路径 → 冻结基线（v1.0）
2. **周滚动**：周会前，计划员把下周工序从 look-ahead 池挑选并指派承诺人 → 周结束自动统计 PPC（完成承诺数/承诺总数，按工序类别）→ 未完成任务进入下周或转受阻（原因码字典）
3. **采购闭环**：需求计划（缺口计算：需求曲线累计 − 在途 − 库存 + 安全库存）→ 询价 → 定标 → 订单 → 到货预约（后勤）→ 验收入库 → 结算付款 → 成本归集
4. **成本月结**：每月 T+1 日跑归集任务：上月全部 领料/台班/分包计量/费用 → ActualCost；重算 EVM 物化表；生成 S 曲线与偏差预警（CPI<0.95 或 SPI<0.95 触发通知）
5. **变更**：现场发起 → 成本员评估（Boq 影响 + 定额换算）+ 计划员评估（CPM 重算）→ 审批（金额阈值分级）→ 基线与预算同步更新（保留变更前后版本）

---

## 7. 技术架构

### 7.1 技术选型

| 层 | 选型 | 备注 |
|---|---|---|
| 后端 | Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 | 与既有栈一致 |
| 任务 | ARQ（Redis）或 Celery | 成本月结、EVM 重算、PPC 统计为定时任务 |
| 前端 | Next.js 14 + TypeScript + Tailwind + shadcn/ui | 中文 UI |
| 甘特 | **vis-timeline**（MIT）或 frappe-gantt（MIT，更简）；CPM 展示够用，交互复杂时评估 dhtmlx（商业） | ⚠ 选型风险点 |
| 图表 | ECharts 5 | S 曲线、资源需求曲线、KPI |
| 数据库 | PostgreSQL 16 + JSONB；PostGIS 预留 | |
| 认证 | JWT + 邮箱验证码（既有偏好）+ 供应商门户 Magic Link | |
| 文件 | 本地卷 → MinIO（可选） | 日志照片、附件 |
| 部署 | Docker Compose + Nginx + Let's Encrypt（阿里云 VPS，既有习惯） | |

### 7.2 仓库结构（monorepo，pnpm workspaces）

```
construction-pm/
├─ apps/
│  ├─ web/            # Next.js 前端
│  └─ api/            # FastAPI 后端
│     ├─ app/
│     │  ├─ modules/ # 每域一个包：progress/ cost/ procurement/ material/ logistics/ core/
│     │  │  ├─ models.py schemas.py services.py routers.py
│     │  └─ ...
│     └─ alembic/
├─ packages/shared/  # 前后端共享类型/常量（原因码、科目枚举）
├─ deploy/           # docker-compose、nginx
└─ docs/             # 本方案、数据字典
```

### 7.3 API 约定
- REST + 资源命名：`/api/v1/projects/{pid}/tasks`、`.../boq-items`、`.../purchase-orders`
- 列表统一 `?cursor=&limit=`；金额一律 `Decimal`（数据库 NUMERIC），禁止 float
- 所有事实表写操作带 `trace`（操作人、来源单据），进 `AuditLog`
- 批量导入：上传 → 校验报告（行级错误）→ 确认提交

---

## 8. 前端信息架构（页面清单）

```
/                      公司驾驶舱（项目组合 KPI）
/projects/[id]         项目驾驶舱（进度/成本/资金/物资 四卡）
/projects/[id]/schedule        甘特（基线+实际+周计划泳道）
/projects/[id]/weekly-plan     周计划与 PPC
/projects/[id]/progress        进度填报
/projects/[id]/budget         预算（WBS×期间矩阵）
/projects/[id]/boq            清单计价五栏表
/projects/[id]/cost           EVM / S曲线 / 现金流
/projects/[id]/changes        变更签证
/suppliers /procurement/{inquiry,contracts,orders,receipts,settlements}
/materials/{stock,issues,waste}
/logistics/{plants,deliveries,camps,workers,diary}
/admin/{users,roles,price-lib,import}
/reports                 报表中心（导出 Excel/PDF）
```

移动端（P5+ 决策）：施工日志/周计划/收货 三个高频场景，H5 响应式先行，微信小程序备选。

---

## 9. 分阶段路线图（含验收标准）

| 阶段 | 内容 | 周期（1 人全职） | 验收标准 |
|---|---|---|---|
| **P0 地基** | 脚手架、认证/租户/项目/RBAC、审计、导入框架、CI | 3 周 | 公司-项目-成员跑通；任意角色越权访问被拒 |
| **P1 进度** | WBS/工序/CPM/基线/周计划/PPC/进度填报/资源需求曲线 | 4 周 | 200 工序项目 CPM 关键路径正确；周会完整走一遍 Last Planner；PPC 自动统计 |
| **P2 成本** | 单价库+Excel 导入、清单五栏表、预算、归集流水线、EVM/S 曲线/现金流、变更签证 | 5 周 | 手工算的 EV/SPI 与系统物化值一致（±0.01）；月结任务无人工干预完成 |
| **P3 采购+物料（MVP 终点）** | 供应商/需求计划/询价/合同/订单/收货/结算 + 仓库收发存/损耗 | 7 周 | **全链路演示**：缺口→询价→定标→订单→预约到货→入库→领料→成本归集→EVM，同一单据链可追溯 |
| **P4 后勤** | 机械台班、到货预约看板、营地、实名制、施工日志（+H5） | 4 周 | 台班自动计成本；日志移动端可填 |
| **P5 增强（可选）** | BIM 挂接（xeokit 独立服务）、报表深化、微信/钉钉通知、多币种 | 按需 | — |

MVP 出口 = P3 末，约 **19 周**。

---

## 10. 风险与对策

| 风险 | 等级 | 对策 |
|---|---|---|
| 地区定额数据无公开源 | 高 | 单价库定位为**可导入的自维护数据库**，Excel 模板 + 校验；不追求内置全量定额 |
| CPM 计算复杂度（千级工序） | 中 | 拓扑排序 + 关键路径迭代，Postgres 内完成；基准测试入 CI |
| 归集口径争议（实际成本多源） | 高 | 归集规则文档化（§6.4）；ActualCost 只增不改 + 冲红；月结前允许人工调整行 |
| 甘特组件 License/性能 | 中 | P1 前一周做 spike：vis-timeline vs frappe-gantt vs dhtmlx 三选一出结论 |
| AGPL 传染 | 低 | 不复制 OCE 代码，仅借鉴设计；未来嵌 BIM 查看器走独立进程（xeokit 为 AGPL） |
| 单人开发周期长 | 中 | 按阶段验收切分，P1 后即可内部试用收集反馈 |

---

## 11. 待确认的开放问题（不阻塞 P0，P1 前需定）

1. **目标用户**：施工企业内部系统，还是要面向业主/监理多方协同（影响角色模型与门户设计）？
2. **多项目组合管理**：是否需要项目群 CPM（跨项目资源冲突）？MVP 建议单项目独立排程。
3. **移动端形态**：H5 / 微信小程序 / APP，何时投入？
4. **分包计量**：按什么口径（形象进度比例 / 实物量 / 节点），影响结算模块字段。
5. **发票/税务**：是否需要对接电子发票（影响结算域范围）。

---

## 12. 下一步（Impl 阶段入口，不在本方案展开）

- 数据字典（全部表 DDL + 枚举字典）
- CPM 算法设计文档（含与 OCE `portfolio` 模块的对照）
- 归集规则矩阵（source × 科目 × WBS 挂接方式）
- 按 plan 技能拆任务（TDD、bite-sized）
