# GD06 第一批 9 张核心表直接覆盖缺口审议 001

> 任务编号：GD06-B1-CANDIDATE-SCOPE-REVIEW-001  
> 第一批 9 表：companies、users、roles、permissions、role_permissions、project_groups、projects、project_teams、user_roles  
> 004 JSON 重算：`DIRECT=0` 为 companies、users、roles、permissions、role_permissions、project_groups；`projects=1`、`project_teams=2`、`user_roles=2`。  
> 本文件只提出测试设计建议，不修改 452 条原始测试计划、004 JSON 或任何数据库对象。

## 0. 覆盖分类口径

- `DIRECT_TABLE_COVERAGE`：直接验证该表的列、键、唯一性、外键、RLS、权限或触发器不变量。
- `SHARED_SECURITY_MECHANISM`：验证跨表共享上下文、RLS 函数、连接池、角色属性等机制；不得升级为 DIRECT。
- `REFERENCE_ONLY`：仅引用表名或 ID，不构成覆盖。
- `STATIC_DDL/文档核对`：静态检查 DDL、唯一键总表或文档一致性；不等于运行时 DIRECT。
- 覆盖缺口等级：`HIGH` 表示核心不变量无 DIRECT 证据；`MEDIUM` 表示已有部分 DIRECT，但关键不变量仍缺直接证据。

## 1. 逐表覆盖缺口处置矩阵

| 表名 | 设计不变量 | 现有测试编号 | 覆盖类型 | 证据位置 | 缺口等级 | 是否必须补测试 | 建议测试方式 |
|---|---|---|---|---|---|---|---|
| companies | PK `id` 即 `tenant_id`；唯一租户根；无 tenant_id/project_id；`UNIQUE(name)`；`tax_no` 可空且未声明 NULLS NOT DISTINCT；状态 active/suspended/closed 不物理删除；TENANT_ROOT 自读 `id = fn_current_tenant_id()`；无上下文或跨租户 0 行；cp_app 无 INSERT/UPDATE/DELETE | T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=0；STATIC=SHARED；非 DIRECT | 004 JSON 覆盖统计；004 矩阵 L526；05 §3.1 L71-L77；04 §4.1 L37-L44；04 §5.2.1 L652-L660；SCOPE §2.2 L79 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：租户根自读、无上下文 0 行、跨租户 0 行、cp_app 无写权；静态核对 PK、唯一 name 与 tax_no 可空语义。前置：SCOPE-OPEN-02 签署。 |
| users | PK `(id)`；`tenant_id NOT NULL → companies(id)`；`UNIQUE(tenant_id,id)`；`UNIQUE(tenant_id,email)`；P0 仅 internal，不建 supplier_id；TENANT_LEVEL RLS | T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=0；STATIC=SHARED；非 DIRECT | 004 矩阵 L527；04 §6.2 L1045-L1051；05 §3.2 L81-L86；04 §4.3 L69-L70；05 §2 L31 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：跨租户 users 查询 0 行、同租户 email 唯一冲突、跨租户 tenant_id 引用被拒；静态核对目标唯一键。 |
| roles | PK `(id)`；`UNIQUE(tenant_id,id)`；`UNIQUE(tenant_id,code)`；租户级内置角色复制、不跨租户共享；TENANT_LEVEL RLS；与 permissions/role_permissions 构成 RBAC 模型 | T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=1；STATIC=SHARED；非 DIRECT | 004 矩阵 L528；05 §3.3 L89-L95；04 §4.3 L73；06 §1 L5-L13 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：同租户 code 唯一冲突、跨租户 roles 隔离、跨租户 role 引用被拒；静态核对 RLS 策略。 |
| permissions | PK `(id)`；`UNIQUE(code)`；GLOBAL_REFERENCE，不做租户复制；code 格式 `module:resource:action`；全局只读，已认证连接可读，cp_app 无写权 | T-001、T-009、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=1；STATIC=SHARED；非 DIRECT | 004 矩阵 L529；05 §3.3 L92；04 §4.3 L74；04 §5.2.1 L660；06 §1 L9-L13 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：全局只读、code 唯一冲突、cp_app 写权限拒绝；静态核对 code 格式规则。不得用 RLS SHARED 推断 permissions 已直接覆盖。 |
| role_permissions | 复合 PK `(tenant_id,role_id,permission_id)`；复合 FK `(tenant_id,role_id) → roles(tenant_id,id)`；`permission_id → permissions(id)` 单列全局 FK；无代理主键；TENANT_LEVEL RLS | T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=1；STATIC=SHARED；非 DIRECT | 004 矩阵 L530；05 §3.3 L93；04 §6.5 L2704-L2705；04 §6.5 R13 L2771-L2772 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：复合 PK 重复拒绝、跨租户 role 引用拒绝、全局 permission 引用允许、RLS 租户隔离；静态核对复合 FK 列序。 |
| project_groups | PK `(id)`；`UNIQUE(tenant_id,id)`；`UNIQUE(tenant_id,code)`；`(tenant_id) → companies(id)`；复合 FK `(tenant_id,manager_id) → users(tenant_id,id)`；TENANT_LEVEL RLS；MVP 保留但不做跨项目 CPM | T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=0；SHARED=10；REFERENCE=0；STATIC=SHARED；非 DIRECT | 004 矩阵 L531；05 §3.4 L97-L102；04 §4.3 L72；04 §6.5 L2696 | HIGH | 是 | 新增真实 PostgreSQL 直接测试：同租户 code 唯一、跨租户 manager 引用被拒、租户隔离；静态核对复合 FK 目标唯一键。 |
| projects | PK `(id)`；`project_id uuid GENERATED ALWAYS AS (id) STORED`；`UNIQUE(tenant_id,id)`、`UNIQUE(tenant_id,project_id)`、`UNIQUE(tenant_id,code)`；复合 FK 指向 project_groups 与 users；group_id 可空且 MATCH SIMPLE 下仅非空生效；PROJECT_LEVEL RLS，要求 tenant 加 project scope | T-014；SHARED：T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=1；SHARED=10；REFERENCE=3；STATIC=SHARED；T-014 仅部分 DIRECT | 004 矩阵 L532；004 JSON T-014；05 §3.5 L104-L110；04 §6.5 L2696-L2697；04 §6.5 FK 审计 L2763-L2764 | HIGH | 是 | T-014 的 wbs 子断言拆分到 P1 后保留 project_id=id 直接测试；新增真实 PostgreSQL 直接测试：PROJECT_LEVEL RLS、同租户 code 唯一、可空 group_id 与复合 FK 行为；静态核对唯一键列序。 |
| project_teams | PK `(id)`；`UNIQUE(tenant_id,id)`；部分唯一 `UNIQUE(tenant_id,project_id,user_id) WHERE left_at IS NULL`；复合 FK 指向 projects、users、roles；离项保留历史并置 left_at；`trg_pt_leave_revoke` 撤销项目角色；项目级 RLS | T-025、T-026；SHARED：T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=2；SHARED=10；REFERENCE=0；T-025/T-026 仅覆盖任职历史与撤权触发 | 004 矩阵 L533；004 JSON T-025/T-026；05 §3.6 L112-L118；04 §6.5 L2698-L2700；06 §2 L32-L39 | MEDIUM | 是 | 保留 T-025/T-026 建议；新增真实 PostgreSQL 直接测试：部分唯一索引重复有效任职、跨项目或跨租户复合 FK 拒绝、RLS 项目隔离。前置：解决 05 §3.6 缺 role_id 与 04 §6.5 要求 role_id 的文档不一致。 |
| user_roles | PK `(id)`；`UNIQUE(tenant_id,id)`；五列唯一 `(tenant_id,user_id,role_id,project_id,supplier_id)` 使用 NULLS NOT DISTINCT；复合 FK 指向 users、roles、projects；公司角色 project_id 为 NULL，项目角色必填且需有效 project_teams；RLS 租户级加项目级；`trg_user_roles_active_membership` 与离项撤销；scope_end 到期过滤不删除 | T-026、T-027；SHARED：T-001、T-005、T-009、T-010、T-011、T-012、T-013 | DIRECT=2；SHARED=10；REFERENCE=2；T-026/T-027 仅覆盖撤权触发与 scope_end 过滤 | 004 矩阵 L534；004 JSON T-026/T-027；05 §3.6.1 L120-L130；04 §6.5 L2701-L2703；06 §2 L33-L42；G0 §SCOPE-OPEN-01 L175-L199 | MEDIUM | 是 | 保留 T-026/T-027 建议；新增真实 PostgreSQL 直接测试：五列 NULLS NOT DISTINCT 唯一冲突、复合 FK 跨租户拒绝、项目角色必须有有效任职、RLS 项目范围；静态核对 supplier_id 决策。前置：SCOPE-OPEN-01 签署。 |

## 2. 逐表审议结论

1. 六张 `DIRECT=0` 表均存在明确、可静态定位且可运行时验证的设计不变量；现有覆盖只来自 SHARED 安全机制和 FK 静态核验，不能计入 DIRECT。
2. `projects`、`project_teams`、`user_roles` 已有 DIRECT 证据，但仅覆盖生成列、任职历史、撤权触发或 scope_end 过滤；复合外键、唯一键、RLS 与部分唯一索引仍有缺口。
3. `permissions` 是 GLOBAL_REFERENCE 表，不应套用租户级 RLS 断言；其直接缺口主要是全局只读和 code 唯一性。
4. `companies` 是唯一租户根，SCOPE-OPEN-02 未签署是其直接 RLS 测试的范围决策依赖。
5. `user_roles` 的五列 NULLS NOT DISTINCT 唯一键受 SCOPE-OPEN-01 的 supplier_id 决策影响，不能凭 SHARED 测试视为已覆盖。
6. `project_teams.role_id` 文档不一致是本轮新增发现：数据字典字段清单与复合外键清单不一致，影响 T-026 类撤权测试的可执行定义。
7. 所有新增测试建议在下一阶段另行设计、编号和审议；本文件不改变原始 452 条测试，也不改变 004 JSON。
