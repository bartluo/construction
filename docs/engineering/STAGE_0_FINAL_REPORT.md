# Stage 0 最终总结与验收报告

> 项目：Construction PM 工程建设项目管理系统  
> 阶段：Stage 0 / P-Plan  
> 日期：2026-12-05  
> 最终状态：**PASS（规划基线通过，等待人工审核；未获得授权不得进入 P0 编码）**

## 1. 阶段执行摘要

本阶段完成了现有仓库调查、原始 PRD 梳理、模块化单体架构、领域边界、数据库逻辑设计、数据字典、RBAC、多租户隔离、核心业务流程、成本归集、CPM、API、前端、测试、部署运维、P0-P5 任务拆分、验收标准和 ADR。

本阶段只新增 `docs/engineering/` 下的规划文档和 ADR；没有创建 FastAPI/Next.js 项目，没有初始化 pnpm workspace，没有安装依赖，没有修改业务配置，没有执行数据库迁移。

## 2. 仓库调查结果

| 项目 | 结论 | 标记 |
|---|---|---|
| 当前目录 | `D:\construction` | FACT |
| 既有文件 | `2026-11-30_103000-construction-pm-plan.md` | FACT |
| 前后端项目 | 未发现 | FACT |
| Git 仓库 | 未发现 `.git` 目录 | FACT |
| Docker/CI 配置 | 未发现 | FACT |
| Python | 3.12.7 可用 | FACT |
| Node.js | v24.22.3 可用 | FACT |
| pnpm | 11.25.0 可用 | FACT |
| Docker/Compose | Docker 29.5.3 / Compose v5.1.4 可用 | FACT |
| PostgreSQL 客户端 | `psql` 未返回版本，无法确认 | UNKNOWN |
| Redis 客户端 | `redis-cli` 未返回版本，无法确认 | UNKNOWN |
| 技术栈落地状态 | 文档中有规划，但代码尚未实施 | FACT |

## 3. 已交付文档清单

| 编号 | 文件 | 内容 |
|---|---|---|
| 01 | `01_SYSTEM_ENGINEERING_PLAN.md` | 总体工程规划、阶段路线、原则和边界 |
| 02 | `02_SYSTEM_ARCHITECTURE.md` | 模块化单体、分层、事件、技术组件 |
| 03 | `03_DOMAIN_DEPENDENCY_MAP.md` | 领域归属、依赖方向、接口和禁止事项 |
| 04 | `04_DATABASE_DESIGN.md` | 数据库约定、RLS、索引、事务、迁移 |
| 05 | `05_DATA_DICTIONARY.md` | 全量核心实体逻辑数据字典和关系图 |
| 06 | `06_RBAC_PERMISSION_MATRIX.md` | 角色、权限点、数据范围和安全设计 |
| 07 | `07_BUSINESS_FLOW_SPEC.md` | 主流程、周计划、采购库存、月结、变更 |
| 08 | `08_COST_AGGREGATION_RULES.md` | 成本归集、幂等、冲正、月结和 EVM 口径 |
| 09 | `09_CPM_ALGORITHM_SPEC.md` | CPM 关系、正反向计算、异常和测试集 |
| 10 | `10_API_CONVENTIONS.md` | REST、响应、分页、错误码、幂等和审计 |
| 11 | `11_FRONTEND_DESIGN_SPEC.md` | 页面信息架构、组件交互、响应式和质量 |
| 12 | `12_TEST_STRATEGY.md` | 测试金字塔、禁 Mock 范围、阶段门禁 |
| 13 | `13_DEPLOYMENT_OPERATIONS.md` | 环境、Compose、密钥、备份、监控、发布 |
| 14 | `14_IMPLEMENTATION_BACKLOG.md` | P0-P5 小任务、依赖、范围和测试要求 |
| 15 | `15_ACCEPTANCE_CRITERIA.md` | 各阶段验收条件和缺陷分级 |
| 16 | `16_OPEN_ISSUES.md` | 待确认事项、影响和建议确认时间 |
| 17 | `ADR/ADR-001` 至 `ADR-012` | 12 份架构决策记录，未确认项标 Proposed |
| 18 | `STAGE_0_FINAL_REPORT.md` | 本最终报告 |

## 4. 架构设计结论

- 第一版采用模块化单体，不采用微服务。
- 模块为 core、progress、cost、procurement、material、logistics。
- 跨模块通过服务接口和 Outbox 事件协作，禁止直接访问其他模块内部表。
- 依赖方向已固定：进度产生资源需求，采购处理履约，物料管理库存，后勤管理机械和现场资源，成本订阅事实并归集。
- 成本和库存采用不可变事实，更正通过冲正或反向流水。

## 5. 核心数据模型结论

- 已覆盖基础域、进度域、成本域、采购域、物料域、后勤域和平台支撑实体。
- 所有项目级业务表统一 `tenant_id + project_id`，主数据和事实表区分生命周期。
- 金额采用 `numeric(18,2)`，单价和数量采用 `numeric(18,4)`，Python 使用 `Decimal`。
- 单据编号、来源幂等键、审计字段、租户索引和事实表不可变规则已定义。
- 项目群、多币种、分包计量口径等未确定内容已登记，未伪装成冻结字段。

## 6. 权限与安全设计结论

- 采用 RBAC + 项目任职 + 数据范围 + 供应商外部身份。
- API 授权、服务层校验、PostgreSQL RLS 三层同时存在。
- 供应商用户只能访问自身供应商身份下被授权的询价、订单和对账数据。
- JWT、Refresh Token、邮箱验证码、Magic Link、附件签名访问、审计防篡改、备份恢复均已形成规范。

## 7. 业务规则设计结论

- CPM 支持 FS、SS、FF、SF、lag、工作日历、零工期、多前驱、循环检测和关键路径。
- Last Planner 明确 Look-ahead、承诺、完成/受阻、原因码和 PPC 分母分子。
- 采购缺口考虑需求、可用库存、冻结、在途和安全库存。
- 库存禁止负余额，批次出库使用事务和锁。
- 成本月结支持幂等归集、失败恢复、关账、补录和 EVM 重算。
- 三单匹配、变更签证、现金流和驾驶舱追溯链路已定义。

## 8. P0-P5 实施路线图

| 阶段 | 周期建议 | 核心退出条件 |
|---|---:|---|
| P0 基础设施 | 3 周 | 认证、租户、项目、RBAC、RLS、审计、CI 跑通 |
| P1 进度 | 4 周 | 200 工序 CPM 正确，周计划/PPC 闭环 |
| P2 成本 | 5 周 | 成本归集、月结、EVM、变更签证可验收 |
| P3 采购与物料 | 7 周 | 缺口到 EVM 全链路可追溯，MVP 结束 |
| P4 后勤 | 4 周 | 台班计成本、预约、营地、实名制、施工日志 |
| P5 增强 | 待估 | BIM、报表深化、通知集成、多币种等 |

19 周为单人全职初步估算，不是固定承诺。

## 9. 未解决问题

关键待确认项包括：

1. 是否包含业主/监理协同。
2. 项目群是否需要跨项目 CPM。
3. 移动端形态。
4. 分包计量口径。
5. 电子发票/税局对接。
6. 甘特图组件、后台任务框架、附件存储和邮件服务。

完整内容见 `16_OPEN_ISSUES.md`。这些事项已显式标记，不影响 Stage 0 文档基线成立，但对应阶段启动前必须确认或采用临时默认方案。

## 10. 主要风险

| 风险 | 等级 | 应对 |
|---|---|---|
| 定额数据无权威公开全量来源 | 高 | 定位为自维护 Excel 导入，不承诺内置全量 |
| 成本口径争议 | 高 | 归集规则评审；关账前试运行；所有调整留痕 |
| 甘特组件性能/License 不确定 | 中 | P1 第 1 周 spike，ADR-008 确认后再开发 |
| 库存并发和负库存 | 中 | 行锁/序列化事务 + P3 并发 E2E |
| 单人 19 周周期偏差 | 中 | 每阶段重估，P3 前不扩大 MVP 范围 |
| RLS 连接池上下文遗漏 | 中 | P0 强制自动化越权测试和连接重置检查 |

## 11. 文档一致性检查结果

| 检查项 | 结果 |
|---|---|
| 模块名称 core/progress/cost/procurement/material/logistics | 一致 |
| WBS 归属 progress、Plant 归属 logistics、库存归属 material | 一致 |
| ActualCost、StockMove、AuditLog 不可变原则 | 一致 |
| `tenant_id`、`project_id` 隔离字段 | 一致 |
| Decimal/numeric 金额规则 | 一致 |
| 采购→收货→入库→领料→成本→EVM 主链路 | 一致 |
| P0-P5 任务编号与阶段验收 | 一致 |
| ADR 未确认状态 | 均标 Proposed，未写成 Accepted |
| 未确认事项 | 已进入 OPEN_ISSUES |

检查方式：文档交叉审阅 + 关键词一致性检索。关键词命中示例：`tenant_id`、`project_id`、`ActualCost`、`StockMove`、`CPM`、`PPC`、`RLS`、`Decimal`、`Outbox`、`WBS` 均在相关文档中出现。

## 12. 代码与配置变更检查

本阶段实际新增内容仅限：

- `D:\construction\docs\engineering\`
- `D:\construction\docs\engineering\ADR\`

未发生以下操作：

- 未创建 FastAPI 或 Next.js 代码项目。
- 未创建或修改 `package.json`、`pyproject.toml`。
- 未初始化 pnpm workspace。
- 未安装依赖。
- 未创建 Docker/CI 配置。
- 未修改环境变量。
- 未连接或修改数据库。
- 未执行迁移、建表或录入业务数据。
- 未启动 P0 实施。

## 13. Stage 0 验收标准核对

18 项验收条件均已满足：仓库调查、架构、领域边界、实体关系、数据字典、RBAC、多租户、成本规则、CPM、采购库存、API/前端、测试、任务清单、验收标准、ADR、一致性检查、禁止范围检查、开放问题登记。

## 14. 是否建议进入 P0

**建议：可以进入 P0，但必须先获得人工明确授权。**

P0 启动前建议用 30 分钟确认 4 个最影响地基的决策：

1. 后台任务框架是否按建议选择 ARQ。
2. 附件本地卷/MinIO 的 P0 默认方案。
3. 邮件服务是否先使用开发环境控制台输出。
4. 项目群 MVP 是否只作为分组实体。

在未获得明确授权前，停止在 Stage 0，不进入 P0 编码。
