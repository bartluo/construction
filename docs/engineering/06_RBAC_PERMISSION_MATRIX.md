# RBAC 权限矩阵

> 本文件为 P0-B Design Review 修订版。四层模型：Permission（权限点）、Role（角色）、Data Scope（数据范围）、Business Constraint（业务约束）。

## 1. 权限模型（四层）

采用 `用户 → 角色（Role）→ 权限点（Permission）`，叠加 **Data Scope（数据范围）** 与 **Business Constraint（业务约束）**：

| 层 | 内容 | 存储 |
|---|---|---|
| Permission | 最小授权单位 `module:resource:action` | permissions（GLOBAL_REFERENCE，全局唯一） |
| Role | 角色 = 权限点集合 + 默认数据范围 | roles、role_permissions |
| Data Scope | 数据范围（tenant/project/warehouse/supplier/document） | user_roles 范围字段 + 服务端计算 |
| Business Constraint | 业务约束（状态、金额阈值、审批/过账/冲正条件） | 服务层规则，不属于权限点本身 |

授权检查顺序（服务端，缺一不可）：

```text
1. 认证：用户身份有效
2. 项目成员/供应商身份：是否在项目或供应商范围内（project_teams / user.supplier_id）
3. 权限点：用户有效角色是否包含该 Permission
4. 数据范围：目标实体 ID 是否落在允许的 tenant/project/warehouse/supplier 范围
5. 业务约束：实体状态是否允许该动作（如已冻结不可改、closing 期间禁止过账）
```

## 2. 项目成员与角色授权唯一权威规则（ACCEPTED）

`project_teams` 与 `user_roles` 分工如下，**不存在两个相互矛盾的授权来源**：

| 表 | 职责 | 说明 |
|---|---|---|
| project_teams | **项目任职/成员关系权威**：用户在哪些项目任职 | 部分唯一索引 `uq_pt_active (tenant_id, project_id, user_id) WHERE left_at IS NULL` 保证同一时间仅一条有效任职；is_owner 标记项目经理；left_at 表示离项（离项后可重新入项生成新记录）；**不含 `role_id`**（D-10 方案 A） |
| user_roles | **角色授权**：用户拥有哪些角色及其数据范围 | 公司角色 project_id=NULL；项目角色 project_id 必填且必须存在于该用户的 project_teams |

权威规则：
1. **用户进入项目的必要条件**：必须先有 project_teams 记录（任职）才能获得项目角色授权。
2. **项目成员必须拥有项目角色**：是——项目角色授权是成员可执行项目内操作的来源；但成员身份（能否看到项目）由 project_teams 决定。
3. **一致性约束**：user_roles 的项目角色行，其 `(tenant_id, user_id, project_id)` 必须存在于 project_teams；**由应用服务在授权变更时校验**。数据库层的强制机制（普通复合外键或触发器）当前没有可成立的设计依据：`uq_pt_active` 为部分唯一索引，不能作为普通外键引用目标；05 §3.6.1 提出的 `trg_user_roles_active_membership` 仅为设计意图，未创建、未验证、未授权。D-10 已明确该机制须**独立审议**，结论未定。
4. **用户离开项目**：project_teams.left_at 置为非空，同时终止该项目下全部项目角色（user_roles.revoked_at 置为当前时间，历史保留）。
5. **公司级角色覆盖项目范围**：公司级角色（scope_type=company）不受项目任职限制，其项目范围 = 全部项目（服务端签发全量 `project_scope` 的已验证上下文 token，而非直接注入 `app.project_scope` GUC）。
6. **临时授权**：user_roles.scope_start/scope_end 定义有效期；到期自动失效，授权检查时过滤过期行。
7. **供应商角色**：user_roles.supplier_id 绑定供应商；供应商用户默认**不能**浏览项目，只能访问与 supplier_id 匹配的询价/订单/对账/收货范围。

## 3. 权限点命名规范（统一）

格式：`module:resource:action`，全小写，下划线连接。

| 段 | 规则 | 示例 |
|---|---|---|
| module | 域：core/progress/cost/procurement/material/logistics/audit | `cost` |
| resource | 实体复数或单数：actual_cost / period / baseline / purchase_order | `actual_cost` |
| action | create/read/update/delete/post/reverse/approve/freeze/close/export/import/audit | `post` |

**本轮命名统一**（修复原文档不一致）：

| 原写法 | 新写法 | 说明 |
|---|---|---|
| `cost:actual:post` | `cost:actual_cost:post` | resource 用实体名 actual_cost |
| `cost:actual_cost:approve` | 拆分为 `cost:actual_cost:approve`（审批归集）与 `cost:actual_cost:post`（过账） | 审批与过账是不同动作 |
| `progress:baseline:freeze` | 保持 `progress:baseline:freeze` | 已合规 |
| `cost:period:close` | 拆分为 `cost:period:close_request` / `cost:period:close_approve` | 发起与审批分离 |
| `cost:period:reopen` | 拆分为 `cost:period:reopen_request` / `cost:period:reopen_approve` | 发起与审批分离 |

### 3.1 通配符规则（Round 3，I02）

**本设计不使用通配符 `*`**：

- 所有权限必须是单一原子 Permission（`module:resource:action` 三要素齐全）。
- 禁止存储含 `*` 的权限点；权限点清单全部展开（见 5.1）。
- 权限继承：角色继承 = 角色拥有权限点集合的并集，无层级继承、无通配符展开。
- 显式拒绝：本设计不引入 DENY 优先级；未授予 = 拒绝。
- 审计记录：每次授权检查记录的最终权限点为原子权限点本身，无通配符解析步骤。
- 若未来确需通配符（如临时大范围授权），必须重新评审本规则并更新 ADR，不得直接使用。

## 4. 操作定义（动作层）

| 动作 | 含义 |
|---|---|
| create | 创建草稿 |
| read | 查看 |
| update | 更新未冻结数据 |
| delete | 仅限草稿或主数据停用，不适用事实流水 |
| post | 过账/发布（生成不可变事实） |
| approve | 审批 |
| reverse | 冲正 |
| freeze | 冻结（基线/期间） |
| close | 关账 |
| export | 导出 |
| import | 批量导入 |
| audit | 查看审计或执行稽核 |

## 5. 角色矩阵（权限点集合）

### 5.1 原子权限点清单（Round 3 完整展开）

每个权限点均为单一 `module:resource:action`，禁止组合写法。清单按模块组织：

**core**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `core:company:create` / `core:company:read` / `core:company:update` | companies | tenant |
| `core:user:create` / `core:user:read` / `core:user:update` / `core:user:disable` | users | tenant |
| `core:role:create` / `core:role:read` / `core:role:update` / `core:role:delete` | roles | tenant |
| `core:role_permission:grant` / `core:role_permission:revoke` | role_permissions | tenant |
| `core:project:create` / `core:project:read` / `core:project:update` / `core:project:close` | projects | tenant/project |
| `core:member:create` / `core:member:read` / `core:member:update` / `core:member:leave` | project_teams | project |
| `core:grant:create` / `core:grant:read` / `core:grant:revoke` | user_roles | tenant/project |
| `core:attachment:create` / `core:attachment:read` / `core:attachment:delete` | attachments | 按挂接对象 |
| `core:audit:read` | audit_logs | tenant/project |
| `core:import:create` / `core:import:confirm` / `core:import:read` | import_jobs | tenant/project |

**progress**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `progress:wbs:create` / `progress:wbs:read` / `progress:wbs:update` / `progress:wbs:delete` | wbs | project |
| `progress:task:create` / `progress:task:read` / `progress:task:update` | tasks | project |
| `progress:task_link:create` / `progress:task_link:update` | task_links | project |
| `progress:schedule:run_cpm` | tasks/task_links | project |
| `progress:calendar:create` / `progress:calendar:read` / `progress:calendar:update` | calendars | project |
| `progress:baseline:create` / `progress:baseline:read` / `progress:baseline:freeze` | plan_baselines | project |
| `progress:weekly_commit:create` / `progress:weekly_commit:read` / `progress:weekly_commit:update` | weekly_commits | project |
| `progress:progress_report:create` / `progress:progress_report:read` / `progress:progress_report:import` | progress_reports | project |
| `progress:resource_demand:create` / `progress:resource_demand:read` / `progress:resource_demand:update` | resource_demands | project |

**cost**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `cost:category:create` / `cost:category:read` / `cost:category:update` | cost_categories | tenant |
| `cost:norm:create` / `cost:norm:read` / `cost:norm:update` / `cost:norm:import` | norm_items/norm_prices | tenant |
| `cost:boq:create` / `cost:boq:read` / `cost:boq:update` / `cost:boq:import` | boq_items | project |
| `cost:budget:create` / `cost:budget:read` / `cost:budget:update` / `cost:budget:approve` | budgets | project |
| `cost:actual_cost:create` / `cost:actual_cost:read` / `cost:actual_cost:post` / `cost:actual_cost:reverse` / `cost:actual_cost:approve` | actual_costs | project |
| `cost:period:close_request` / `cost:period:close_approve` / `cost:period:reopen_request` / `cost:period:reopen_approve` | period_closes | project |
| `cost:evm:read` / `cost:evm:export` | earned_values | project |
| `cost:change_order:create` / `cost:change_order:read` / `cost:change_order:update` / `cost:change_order:approve` | change_orders | project |
| `cost:sub_contract:create` / `cost:sub_contract:read` / `cost:sub_contract:update` | sub_contracts | project |

**procurement**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `procurement:supplier:create` / `procurement:supplier:read` / `procurement:supplier:update` | suppliers | tenant |
| `procurement:req:create` / `procurement:req:read` / `procurement:req:update` / `procurement:req:approve` | purchase_reqs | project |
| `procurement:inquiry:create` / `procurement:inquiry:read` / `procurement:inquiry:update` / `procurement:inquiry:close` | inquiries | project |
| `procurement:quote:create` / `procurement:quote:read` | inquiry_quotes | 供应商/项目 |
| `procurement:award:create` / `procurement:award:read` / `procurement:award:approve` | award_records | project |
| `procurement:contract:create` / `procurement:contract:read` / `procurement:contract:update` | purchase_contracts | tenant |
| `procurement:purchase_order:create` / `procurement:purchase_order:read` / `procurement:purchase_order:update` / `procurement:purchase_order:approve` | purchase_orders | project |
| `procurement:goods_receipt:create` / `procurement:goods_receipt:read` / `procurement:goods_receipt:post` | goods_receipts | project |
| `procurement:settlement:create` / `procurement:settlement:read` / `procurement:settlement:update` / `procurement:settlement:approve` | settlements | project |
| `procurement:payment_request:create` / `procurement:payment_request:read` / `procurement:payment_request:approve` | payment_requests | project |

**material**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `material:material:create` / `material:material:read` / `material:material:update` | materials | tenant |
| `material:warehouse:create` / `material:warehouse:read` / `material:warehouse:update` | warehouses | tenant/project |
| `material:stock:read` | stock_batches | project/warehouse |
| `material:stock_move:create` / `material:stock_move:post` | stock_moves | project/warehouse |
| `material:issue:create` / `material:issue:read` / `material:issue:update` / `material:issue:approve` | material_issues | project |
| `material:transfer:create` / `material:transfer:read` / `material:transfer:update` / `material:transfer:approve` / `material:transfer:execute` / `material:transfer:cancel` | stock_transfers | project（来源/目标两端） |
| `material:stock_adjust:create` / `material:stock_adjust:approve` | stock_moves(adjust) | project/warehouse |
| `material:waste:read` / `material:waste:export` | waste_reports | project |

**logistics**

| 权限点 | 资源实体 | 数据范围 |
|---|---|---|
| `logistics:plant:create` / `logistics:plant:read` / `logistics:plant:update` | plants | tenant |
| `logistics:plant_hour:create` / `logistics:plant_hour:read` / `logistics:plant_hour:post` / `logistics:plant_hour:reverse` | plant_hours | project |
| `logistics:delivery_booking:create` / `logistics:delivery_booking:read` / `logistics:delivery_booking:update` | delivery_bookings | project |
| `logistics:site_worker:create` / `logistics:site_worker:read` / `logistics:site_worker:update` | site_workers | tenant |
| `logistics:site_diary:create` / `logistics:site_diary:read` / `logistics:site_diary:update` | site_diaries | project |
| `logistics:camp:create` / `logistics:camp:read` / `logistics:camp:update` | camps/camp_rooms | tenant |

> 全部权限点均为原子权限；角色矩阵引用上表清单，角色 × 权限点的精确集合在 P0-CORE-07 落地时以本清单为准。

### 5.2 角色 × 权限点集合

| 角色 | 核心权限点集合 | 租户范围 | 项目范围 | 仓库范围 | 供应商范围 | 单据范围 | 审批 | 过账 | 冲正 | 导出 |
|---|---|---|---|---|---|---|---|---|---|---|
| 系统管理员 | `core:company:create/read/update`、`core:user:*`（全部 4 项原子权限）、`core:role:*`、`core:role_permission:*`、`core:audit:read`；**不含财务过账/冲正/成本审批** | 单租户 | 全部项目（业务只读） | - | - | - | 仅组织类 | 否 | 否 | 是 |
| 公司管理层 | `core:project:create/read/update/close`、`core:grant:*`、全模块 read/export、`cost:budget:approve`、`cost:period:close_approve`、`cost:period:reopen_approve`、`procurement:purchase_order:approve`、`procurement:settlement:approve`、`material:transfer:approve`（跨项目调拨审批层级 PD-11 OPEN） | 单租户 | 全部项目 | - | - | - | 预算/期间/大额订单 | 否 | 否 | 是 |
| 项目总工 | `progress:wbs:*`、`progress:task:*`、`progress:schedule:run_cpm`、`progress:baseline:create/read/freeze`、`progress:weekly_commit:*`、`cost:change_order:approve`、`cost:budget:approve`（项目内）、全模块 read | 单租户 | 已任职项目 | - | - | 项目内 | 变更/基线/预算 | 否 | 否 | 是 |
| 计划员 | `progress:wbs:create/update`、`progress:task:create/update`、`progress:schedule:run_cpm`、`progress:weekly_commit:create/read/update`、`progress:progress_report:create/read/import`、`progress:resource_demand:create/read/update` | 单租户 | 已任职项目 | - | - | 项目内 | 否 | 否 | 否 | 是 |
| 造价员 | `cost:norm:*`（公司级 4 项）、`cost:boq:*`（4 项）、`cost:budget:create/read/update`、`cost:evm:read/export` | 单租户 | 已任职项目 + 公司定额库 | - | - | 项目内 | 否（预算审批另设） | 否 | 否 | 是 |
| 成本员 | `cost:actual_cost:create/read/post`、`cost:actual_cost:reverse`（发起）、`cost:period:close_request`、`cost:period:reopen_request`、`cost:sub_contract:*`、`cost:change_order:create/read/update`、`cost:evm:read/export`、`core:audit:read`（成本域） | 单租户 | 已任职项目 | - | - | 项目内 | 否（发起） | 是 | 是（需审批后执行） | 是 |
| 采购员 | `procurement:supplier:*`、`procurement:req:*`、`procurement:inquiry:*`、`procurement:quote:*`、`procurement:award:*`、`procurement:contract:*`、`procurement:purchase_order:create/read/update`、`procurement:goods_receipt:create/read/post`、`procurement:settlement:*`、`procurement:payment_request:*` | 单租户 | 已任职项目/公司采购组织 | - | 负责的供应商 | 自己负责单据 | 订单审批另设 | 否 | 否 | 是 |
| 仓库管理员 | `material:material:read`、`material:warehouse:*`、`material:stock:read`、`material:stock_move:create/post`、`material:issue:create/read/update/approve`、`material:stock_adjust:create`、`material:transfer:create/read/update/execute/cancel`（跨项目调拨审批另设；R15-I01：端点修改需同时具备新旧两端项目范围） | 单租户 | 已任职项目 | 管辖仓库 | - | 管辖仓库单据 | 领料审批 | 是（入库/出库过账） | 否 | 是 |
| 机械员 | `logistics:plant:create/read/update`、`logistics:plant_hour:create/read/post` | 单租户 | 已任职项目 | - | - | 项目内 | 否 | 是（台班过账） | 否（冲正另设审批） | 是 |
| 资料员 | `core:attachment:create/read/delete`、`logistics:site_diary:create/read/update`、全模块 read | 单租户 | 已任职项目 | - | - | 项目内 | 否 | 否 | 否 | 是 |
| 安全员 | `logistics:site_worker:create/read/update`、`logistics:site_diary:read`、`core:audit:read`（安全域） | 单租户 | 已任职项目 | - | - | 项目内 | 否 | 否 | 否 | 是 |
| 供应商用户 | `procurement:quote:create/read`（被邀请询价）、`procurement:goods_receipt:read`（被授权收货）、`procurement:settlement:read`（被授权对账）、`core:attachment:read`（自身单据附件） | 单租户 | **默认无项目浏览权** | - | 自身 supplier_id | 仅被授权单据 | 否 | 否 | 否 | 否 |

> 角色矩阵中 `*` 仅表示"引用 5.1 清单中该资源全部原子权限点"，存储与授权检查时仍是单个原子权限，不存储通配符。

## 6. 数据范围与业务约束分离

- **Data Scope**：决定"能看/能改哪些行"（tenant/project/warehouse/supplier/document 范围），由 user_roles 范围字段 + 服务端签发的已验证上下文（`security.app_contexts` token）表达，**不再由 `app.project_scope` GUC 直接表达**。
- **Business Constraint**：决定"在什么状态下允许该动作"，如已冻结不可改、closing 期间禁止过账、已关账禁止冲正直改（只能下期调整）、负库存禁止出库、金额阈值触发审批。
- **分离原则**：权限点只管"动作类型 + 数据范围"，业务状态规则写在服务层，不在权限点里混入状态条件。
- **R15-I01 跨项目调拨职责分离**：`material:transfer:create` 允许单侧成员发起（对应数据库 INSERT 的 OR 项目范围）；`material:transfer:approve` 与 `material:transfer:execute` 分离（审批层级 PD-11 OPEN）；修改已存在调拨单的两端项目/仓库不是普通 `update` 权限即可完成——数据库触发器要求调用者同时具备变更前后两端项目范围（或公司管理员），单侧成员即使拥有 `material:transfer:update` 也会被数据库拒绝。**跨项目调拨的 execute（最终库存变更）同样要求调用者同时具备来源与目标项目范围或公司管理员**，防止单侧成员"发起→自行审批→自行执行"；单侧成员仍可发起、查看与推进状态。单侧修改本端字段是否允许为 PD-16 OPEN（当前 fail-closed）。
- **R16-I01 数据库权限边界（不得扩大）**：本节权限点是**应用层**权限，不改变数据库对象授权。cp_app / cp_worker / cp_audit_ro 仅获得 `public.fn_context_open / fn_context_close / fn_current_*` 的 EXECUTE；对 `security.app_contexts / app_context_secrets` 无任何表权限；cp_admin 与 PUBLIC 无上下文函数 EXECUTE；cp_migration 拥有 `security` schema 但不参与业务上下文签发。任何角色都不会因上下文方案获得额外业务表 DML，RLS 策略仍按表级 GRANT 收敛。
- **HOLD-001 AUDIT-01（负责人已批准方案 A）**：`cp_audit_ro` **无 BYPASSRLS**，仅 SELECT，数据库行级可见性受 RLS 约束（tenant/project），必须使用已验证上下文，无有效上下文 fail-closed；不得用作跨租户导出账号或 API/Worker 共享账号。本节应用层权限点不变。方案 B **NOT APPROVED / DEFERRED**；未来独立导出通道需另建角色与独立凭据/部署/授权/日志/告警。实施仍受 AUDIT-D4 限制（设计批准 ≠ 数据库实施授权）。见 `docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`。

## 7. 职责分离规则（ACCEPTED）

1. **单据发起人与审批人分离**：创建/提交人与审批人不得为同一用户；系统强制检查。
2. **成本调整发起人与审批人分离**：成本员发起冲正/调整，由管理层或成本主管审批后执行。
3. **库存盘点人与调整审批人分离**：盘盈/盘亏调整发起与审批分离。
4. **关键审批动作保留审计**：approve/close/freeze/reverse 全部写入 AuditLog。
5. **管理员不默认拥有财务权限**：系统管理员仅组织管理 + 只读；财务过账/冲正/审批权需显式授权。
6. **供应商用户默认不能浏览项目**：无项目范围、无项目权限点；仅供应商门户范围可见。

## 8. 数据范围矩阵

| 角色类型 | 租户范围 | 项目范围 | 单据限制 |
|---|---|---|---|
| 系统管理员 | 单租户 | 全部项目（业务只读） | 组织与审计 |
| 公司管理层 | 单租户 | 全部项目 | 审批按金额阈值 |
| 项目总工/计划员/成本员等 | 单租户 | 已任职项目（project_teams） | 项目内按权限点 |
| 采购员 | 单租户 | 已任职项目/公司采购组织 | 仅自己负责供应商/单据可编辑 |
| 仓库管理员 | 单租户 | 已任职项目 | 仅管辖仓库 |
| 供应商用户 | 单租户 | 无项目浏览权 | supplier_id 匹配且单据已发布/被授权 |

## 9. 安全设计

1. JWT Access Token 建议 15 分钟；Refresh Token 7-30 天，服务端可撤销，轮换发放。
2. 邮箱验证码用于登录或敏感操作二次验证；验证码 5-10 分钟过期，限制尝试次数。
3. 供应商 Magic Link 一次性使用，最短有效期 15 分钟，最长 24 小时，绑定供应商和单据范围。
4. 每个 API 同时做认证、权限点、项目成员、数据范围、实体状态五类校验。
5. PostgreSQL RLS 兜底；连接池上下文用事务级 `set_config(..., true)`，归还自动失效。
6. 所有对象 ID 访问必须检查所属项目，防止跨项目 IDOR（通过改 URL 中的 ID 越权）。
7. 附件通过后端授权或短期签名 URL 访问，不能使用永久公开链接。
8. AuditLog 只追加，数据库账号不给应用用户 UPDATE/DELETE 权限。
9. 证件号、银行账号、密码哈希加密或脱敏；日志禁止打印密码、Token、完整证件号。
10. 备份每日一次，保留 30 天；每月做一次恢复演练，RPO 建议 24 小时，RTO 建议 4 小时。

## 10. 冲突处理

权限拒绝默认返回 403；未登录返回 401；资源不存在和无权限对外可统一返回 404，避免向供应商枚举项目 ID。所有拒绝事件记录安全审计。

## 11. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | 四层模型；权限点命名统一（修复 cost:actual:post 等）；新增权限点清单与角色集合；project_teams/user_roles 唯一权威规则；职责分离规则；供应商默认无项目浏览权 | BLOCKER-04/05；ISSUE-07 | ACCEPTED（负责人指定）；PROPOSAL（未指定细节） |
| 2026-12-06 | P0-B Design Review Round 3 | 权限点全部原子化（I01）；通配符规则（I02，禁用 `*`）；期间权限拆分 close_request/close_approve/reopen_request/reopen_approve（B06）；角色矩阵更新为原子权限引用 | R3-B06；R3-I01/I02 | ACCEPTED（规则统一） |
| 2026-12-07 | P0-B Design Review Round 15 | 补齐 `material:transfer:*` 原子权限点与仓库管理员/公司管理层角色引用；明确 create 单侧发起、approve/execute 分离、端点修改需双端范围；PD-11/PD-16 OPEN | R15-I01 | DESIGN_REVISED（权限点）；PD-11/PD-16 OPEN |
