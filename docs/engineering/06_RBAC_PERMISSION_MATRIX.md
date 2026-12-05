# RBAC 权限矩阵

## 1. 权限模型

采用 `用户 → 用户角色 → 权限点` 的 RBAC，并叠加项目任职和数据范围。

- 公司级角色：跨项目查看或管理，数据范围为 tenant。
- 项目级角色：默认仅限被分配项目，数据范围为 project。
- 供应商角色：数据范围限定 supplier_id，只能访问被授权询价、订单、对账。
- 单据级权限：审批、作废、冲正、导出等敏感动作独立授权。

权限点格式：`模块:资源:动作`，例如 `cost:actual_cost:approve`。

## 2. 操作定义

| 操作 | 含义 |
|---|---|
| C | Create，创建 |
| R | Read，查看 |
| U | Update，更新未冻结数据 |
| D | Delete，仅限草稿或主数据停用，不适用事实流水 |
| A | Approve，审批/过账/关账 |
| E | Export，导出 |
| I | Import，批量导入 |
| X | Audit，查看审计或执行稽核 |

## 3. 角色矩阵

| 角色 | core | progress | cost | procurement | material | logistics |
|---|---|---|---|---|---|---|
| 系统管理员 | C/R/U/D/E/I/X | R | R | R | R | R |
| 公司管理层 | R/E | R/E | R/E/A | R/E | R/E | R/E |
| 项目总工 | R | C/R/U/A/E | R/A | R | R/E | R/E |
| 计划员 | R | C/R/U/E/I | R | R | R | R |
| 造价员 | R | R | C/R/U/E/I | R | R | - |
| 成本员 | R | R/E | C/R/U/A/E/I/X | R/E | R/E | R/E |
| 采购员 | R | R | R | C/R/U/A/E/I | R | R |
| 仓库管理员 | R | R | R | R | C/R/U/A/E/I | R |
| 机械员 | R | R | R | R | R | C/R/U/A/E |
| 资料员 | C/R/U/E | R | R | R | R | R/E |
| 安全员 | R | R | R | - | - | R/E/X |
| 供应商用户 | R 自身资料 | - | - | R 授权单据 | R 授权收货 | R 授权预约 |

说明：`-` 表示默认无权限；所有例外权限必须通过 user_roles 或临时授权单记录，不能私下给数据库权限。

## 4. 数据范围

| 角色 | 租户范围 | 项目范围 | 单据限制 |
|---|---|---|---|
| 系统管理员 | 单租户 | 全部项目 | 不默认拥有财务过账权 |
| 公司管理层 | 单租户 | 全部项目 | 审批按金额阈值 |
| 项目总工/计划员/成本员等 | 单租户 | 已任职项目 | 项目内按模块授权 |
| 采购员 | 单租户 | 授权项目或公司采购组织 | 仅自己负责供应商/单据可编辑 |
| 仓库管理员 | 单租户 | 授权项目/仓库 | 仅限管辖仓库 |
| 供应商用户 | 单租户 | 不授予项目浏览权 | supplier_id 匹配且单据已发布 |

## 5. 关键权限点

| 权限点 | 建议角色 | 数据范围 |
|---|---|---|
| `core:project:create` | 系统管理员、公司管理层 | tenant |
| `core:user:manage` | 系统管理员 | tenant |
| `progress:schedule:run_cpm` | 项目总工、计划员 | project |
| `progress:baseline:freeze` | 项目总工 | project |
| `cost:budget:approve` | 公司管理层、项目总工 | project |
| `cost:actual:post` | 成本员、系统任务 | project |
| `cost:period:close` | 成本员发起、管理层审批 | project |
| `procurement:po:approve` | 采购负责人、管理层 | tenant/project |
| `material:stock:adjust` | 仓库主管、成本员复核 | warehouse/project |
| `logistics:plant_hour:post` | 机械员 | project |
| `audit:log:read` | 系统管理员、安全员、成本员按域 | tenant/project |

## 6. 安全设计

1. JWT Access Token 建议 15 分钟；Refresh Token 7-30 天，服务端可撤销，轮换发放。
2. 邮箱验证码用于登录或敏感操作二次验证；验证码 5-10 分钟过期，限制尝试次数。
3. 供应商 Magic Link 一次性使用，最短有效期 15 分钟，最长 24 小时，绑定供应商和单据范围。
4. 每个 API 同时做认证、权限点、项目成员、数据范围、实体状态五类校验。
5. PostgreSQL RLS 兜底；连接池每次借出设置租户上下文，归还时重置。
6. 所有对象 ID 访问必须检查所属项目，防止跨项目 IDOR（通过改 URL 中的 ID 越权）。
7. 附件通过后端授权或短期签名 URL 访问，不能使用永久公开链接。
8. AuditLog 只追加，数据库账号不给应用用户 UPDATE/DELETE 权限。
9. 证件号、银行账号、密码哈希加密或脱敏；日志禁止打印密码、Token、完整证件号。
10. 备份每日一次，保留 30 天；每月做一次恢复演练，RPO 建议 24 小时，RTO 建议 4 小时。

## 7. 冲突处理

权限拒绝默认返回 403；未登录返回 401；资源不存在和无权限对外可统一返回 404，避免向供应商枚举项目 ID。所有拒绝事件记录安全审计。
