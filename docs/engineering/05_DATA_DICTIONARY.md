# 完整数据字典

> 本文件为 P0-B Design Review 修订版。状态：逻辑数据字典，不是 DDL，未创建数据库表。未确认字段标注 `[待确认]`。
> 每张表标注表类型（定义见 04_DATABASE_DESIGN.md 第 4.2 节）：
> TENANT_ROOT / TENANT_LEVEL / PROJECT_LEVEL / GLOBAL_REFERENCE / CONNECTION_TABLE / IMMUTABLE_FACT。

## 1. 通用字段

除连接表和不可变事件外，业务表默认包含以下字段；**字段是否必填以表类型为准**：

| 字段 | 类型 | TENANT_LEVEL | PROJECT_LEVEL | 说明 |
|---|---|---:|---:|---|
| id | uuid | 否 | 否 | 主键，建议 UUID v7 |
| tenant_id | uuid | 否 | 否 | 公司租户，外键 companies.id（TENANT_ROOT 无此字段） |
| project_id | uuid | 无此字段 | 否 | **仅 PROJECT_LEVEL 表必填**；TENANT_LEVEL 表不得误加必填 project_id |
| created_at | timestamptz | 否 | 否 | 创建时间 |
| updated_at | timestamptz | 否 | 否 | 更新时间 |
| created_by | uuid | 否 | 否 | 创建人 |
| updated_by | uuid | 否 | 否 | 更新人 |
| deleted_at | timestamptz | 是 | 是 | 主数据软删除；事实表不用 |
| version | integer | 否 | 否 | 乐观锁版本 |
| snapshot | jsonb | 是 | 是 | 跨模块历史快照 |

通用索引：外键索引、`(tenant_id, project_id)`（PROJECT_LEVEL）、`(tenant_id, status)`、`(tenant_id, doc_number)`。事实表追加期间和 WBS 索引。

## 2. 表类型总表

| 表 | 类型 | tenant_id | project_id |
|---|---|---|---|
| companies | TENANT_ROOT | 无 | 无 |
| users | TENANT_LEVEL | 否 | 无 |
| roles | TENANT_LEVEL | 否 | 无 |
| permissions | GLOBAL_REFERENCE | 无 | 无 |
| role_permissions | CONNECTION_TABLE | 否 | 无 |
| user_roles | CONNECTION_TABLE | 否 | 可空（公司角色为 NULL，项目角色必填） |
| project_groups | TENANT_LEVEL | 否 | 无 |
| projects | PROJECT_LEVEL | 否 | 否（project_id=id） |
| project_teams | CONNECTION_TABLE | 否 | 否 |
| audit_logs | IMMUTABLE_FACT | 否 | 可空（按审计对象） |
| notices / notifications | TENANT_LEVEL | 否 | 无 |
| attachments | TENANT_LEVEL | 否 | 可空（按挂接对象） |
| document_sequences | TENANT_LEVEL | 否 | 可空（项目级单据编号时必填） |
| approval_instances / approval_records | TENANT_LEVEL | 否 | 可空 |
| import_jobs / import_errors | TENANT_LEVEL | 否 | 可空 |
| idempotency_records | TENANT_LEVEL | 否 | 无 |
| outbox_events / business_event_logs | IMMUTABLE_FACT | 否 | 可空 |
| period_closes | PROJECT_LEVEL | 否 | 否 |
| wbs / tasks / task_links / plan_baselines / baseline_items | PROJECT_LEVEL | 否 | 否 |
| weekly_commits / progress_reports / resource_demands | PROJECT_LEVEL | 否 | 否 |
| crews / workforces | TENANT_LEVEL（班组可跨项目） | 否 | 可空 |
| cost_categories / norm_items / norm_prices | TENANT_LEVEL | 否 | 无 |
| boq_items / boq_links / budgets / actual_costs / earned_values | PROJECT_LEVEL | 否 | 否 |
| cash_flow_plans / payment_records / change_orders / sub_contracts | PROJECT_LEVEL | 否 | 否 |
| suppliers / purchase_contracts | TENANT_LEVEL | 否 | 无 |
| purchase_reqs / req_lines / inquiries / quotes / award_records | PROJECT_LEVEL | 否 | 否 |
| purchase_orders / po_lines / goods_receipts / gr_lines | PROJECT_LEVEL | 否 | 否 |
| settlements / payment_requests | PROJECT_LEVEL | 否 | 否 |
| materials / material_uom_conversions | TENANT_LEVEL | 否 | 无 |
| warehouses | TENANT_LEVEL（唯一分类） | 否 | 公司仓无，项目仓必填（CHECK） |
| stock_batches / stock_moves / material_issues / issue_lines / waste_reports | PROJECT_LEVEL | 否 | 否 |
| stock_transfers / stock_transfer_lines / stock_transfer_executions | TENANT_LEVEL（调拨无单一归属项目） | 否 | 无（source/target_project_id 为业务字段） |
| plants | TENANT_LEVEL | 否 | 无 |
| plant_hours / delivery_bookings / yard_slots / site_diaries | PROJECT_LEVEL | 否 | 否 |
| camps / camp_rooms / site_workers / site_worker_dailies | TENANT_LEVEL（唯一分类） | 否 | 可空（上下文） |
| occupancies | TENANT_LEVEL（唯一分类） | 否 | 可空（上下文） |

> Round 3 唯一分类规则：每张表只有一个主归属类型；`project_id` 可空列只是业务上下文，不改变类型（见 04 §4.2）。

## 3. core 基础与平台支撑

### 3.1 companies【TENANT_ROOT】

- 职责：唯一租户根表；`id` 即 `tenant_id`。
- 主键：id。**自身不设置 tenant_id，不设置 project_id**。
- 核心字段：name varchar(200) NOT NULL；short_name varchar(50) NULL；status varchar(20) NOT NULL DEFAULT 'active'；tax_no varchar(50) NULL；contact_name varchar(100) NULL；contact_phone varchar(30) NULL。
- 唯一：`name` 全局唯一；`tax_no` 可空唯一（PostgreSQL 允许 NULL 多行，同一税号不可重复）。**不再使用 `uk_companies_tax_no(tenant_id?)` 歧义写法**。
- 审计：创建和停用入 AuditLog。生命周期：active/suspended/closed，不物理删除。

> **R16-I01 上下文真实性**：`companies.id` 仍是租户根；但会话的 tenant/project/role/supplier 上下文**不再来自 `app.*` GUC**，而来自 `security.app_contexts` 中由 `fn_context_open` 签发的 token 登记行（绑定 backend_pid + xact_id + session_user + TTL）。RLS 通过 `fn_current_tenant_id()` 等辅助函数读取已验证上下文；直接 `SET app.tenant_id` 不构成授权。详见 04 §5.3。

### 3.2 users【TENANT_LEVEL】

- 职责：内部用户账号，按创建公司归租户。
- 核心字段：tenant_id uuid NOT NULL（FK companies.id）；email varchar(255) NOT NULL；phone varchar(30) NULL；display_name varchar(100) NOT NULL；user_type varchar(20) NOT NULL DEFAULT 'internal' CHECK user_type IN ('internal')（P0 枚举仅 internal；supplier 类型在 P3 通过迁移扩展）；status varchar(20) NOT NULL；last_login_at timestamptz NULL；password_hash varchar(255) NULL。
- **supplier_id 生命周期（Round 3，B04）**：P0 不创建 supplier_id 列，也不要求指向尚未创建的 suppliers；P3 建立 suppliers 表后，通过明确 Alembic 迁移新增 `supplier_id uuid NULL` 与 `(tenant_id, supplier_id)` 外键，并将 user_type CHECK 扩展为 `internal/supplier`。
- 唯一：`(tenant_id, email)`。
- 敏感：手机号、证件、密码哈希脱敏展示；供应商 Magic Link token 不落长期明文。

### 3.3 roles / permissions / role_permissions / user_roles

- **roles**【TENANT_LEVEL】：角色定义。字段 code varchar(50)、name、scope_type company/project/supplier、status。唯一 `(tenant_id, code)`；内置角色由各租户初始化时复制，不跨租户共享。
- **permissions**【GLOBAL_REFERENCE】：权限点，全局共享，`code` 全局唯一，不按租户复制。字段 code（`module:resource:action`，见 06 文档）、module、resource、action、name、status。命名示例：`cost:actual_cost:post`、`cost:period:close`。
- **role_permissions**【CONNECTION_TABLE】：字段 tenant_id、role_id（FK 本租户 roles）、permission_id（FK 全局 permissions），联合主键 `(tenant_id, role_id, permission_id)`。复合外键 `(tenant_id, role_id)` 指向 roles。
- **user_roles**【CONNECTION_TABLE】：**角色授权记录**，完整定义见 §3.6.1。唯一 `(tenant_id, user_id, role_id, project_id, supplier_id)` 中可空列用 `NULLS NOT DISTINCT` 处理。
- 规则：公司角色和项目角色用 scope_type 区分；用户可跨项目任职；供应商角色仅能绑定 supplier_id（P3 起）。**user_roles 与 project_teams 职责分工见 06 文档第 2 节（唯一权威规则）**。

### 3.4 project_groups【TENANT_LEVEL】

- 职责：项目群。**PROPOSAL：MVP 保留实体但不做跨项目 CPM**。
- 字段：tenant_id NOT NULL、code、name、manager_id、status、description。
- 外键：`(tenant_id)`、`(tenant_id, manager_id)` 指向同租户 users。唯一 `(tenant_id, code)`。
- 待确认：项目群是否只是分组，还是承担独立考核和资源冲突管理（OPEN，见 P0_B_OPEN_DECISIONS）。

### 3.5 projects【PROJECT_LEVEL】

- 职责：项目主数据和统一项目身份；**project_id = id（生成列），与 tenant_id 一起作为复合键暴露**。
- 字段：id、tenant_id NOT NULL、**project_id uuid GENERATED ALWAYS AS (id) STORED**、group_id uuid NULL、code varchar(50) NOT NULL、name varchar(200) NOT NULL、location varchar(255)、status varchar(20)、contract_amount numeric(18,2)、start_date date、planned_end_date date、actual_end_date date、project_manager_id uuid NOT NULL。
- 外键：`(tenant_id, group_id)` 指向 project_groups；`(tenant_id, project_manager_id)` 指向同租户 users。
- 唯一：`(tenant_id, code)`；**`UNIQUE (tenant_id, project_id)`** 供 wbs/plan_baselines 等复合外键引用。
- 状态：planning/active/suspended/completed/closed。

### 3.6 project_teams【CONNECTION_TABLE】

- 职责：**项目任职/成员关系权威记录**（谁在哪个项目任职）；支持多次任职历史。
- 字段：tenant_id、project_id、user_id、joined_at、left_at NULL、is_owner boolean。**不含 `role_id`**（D-10 决策，2026-12-13：项目负责人批准方案 A，`project_teams` 不设 `role_id`，不建立 `project_teams → roles` 外键；项目角色归属由 `user_roles` 表达）。
- 外键：`(tenant_id, project_id)` 指向 projects；`(tenant_id, user_id)` 指向 users。
- **唯一约束（Round 3，I03）**：`CREATE UNIQUE INDEX uq_pt_active ON project_teams (tenant_id, project_id, user_id) WHERE left_at IS NULL;` —— 同一时间只能存在一条有效任职；离项后 left_at 非空，允许重新入项生成新记录。
- 生命周期：离项保留历史记录（left_at 非空），不删除。用户离开项目后，对应项目角色的 user_roles 由撤销流程终止（见 06 文档）。

### 3.6.1 user_roles【CONNECTION_TABLE】

- 职责：**角色授权记录**；项目角色只对**有效任职**生效。
- 字段：tenant_id、user_id、role_id、project_id NULL（公司角色 NULL，项目角色必填）、supplier_id NULL（供应商角色，P3 起）、scope_start/scope_end、granted_by、revoked_at。
- 唯一：`(tenant_id, user_id, role_id, project_id, supplier_id)` 用 `NULLS NOT DISTINCT`（PG16 可用）。
- **有效成员约束（Round 3，I04）**：项目角色行（project_id NOT NULL）必须存在一条对应 `(tenant_id, project_id, user_id)` 且 `left_at IS NULL` 的 project_teams 有效任职。
  - 复合外键职责：`(tenant_id, user_id)`、`(tenant_id, role_id)`、`(tenant_id, project_id)` 保证同租户/同项目引用存在（目标唯一键见 04 §6.5）。以上均为 `user_roles` **自身**的外键；`project_teams` 不设 `role_id`（D-10 方案 A），**当前文档未定义指向 `project_teams` 的三列普通复合外键**。
  - **触发器设计意图（未实现、未验证、未授权，实现方向待审议）**：`trg_user_roles_active_membership` 拟在 INSERT/UPDATE 时校验有效任职存在，否则拒绝；`project_teams` 离项时（left_at 从 NULL→非空）拟触发 `trg_pt_leave_revoke`，将该用户该项目下未撤销的项目角色 `revoked_at` 置为当前时间（角色立即失效）。两者均仅有文档设计意图，**尚无 DDL、未在真实 PostgreSQL 验证**。
  - 临时授权过期：授权检查过滤 `scope_end < now()` 的行；到期不自动删除（保留审计）。
  - 重新入项：生成新 project_teams 记录后，可重新授权新 user_roles 行。
  - **有效任职一致性的数据库强制机制尚未决定**：D-10 已明确该机制须独立审议；在机制决定前，不得描述为已由数据库强制，也不得据本文档创建无设计依据的普通复合外键。
- 规则：公司角色和项目角色用 scope_type 区分；用户可跨项目任职；供应商角色仅能绑定 supplier_id（P3）。

### 3.7 audit_logs【IMMUTABLE_FACT】

- 职责：防篡改操作审计。
- 字段：tenant_id NOT NULL、actor_id、module、entity_type、entity_id、action、before_data jsonb、after_data jsonb、request_id、ip inet、user_agent、occurred_at。
- 索引：`(tenant_id,occurred_at)`、`(entity_type,entity_id)`、`(actor_id,occurred_at)`。
- 规则：只追加；应用不提供 update/delete 接口。

### 3.8 notices / notifications【TENANT_LEVEL】

- notices：站内公告，字段 tenant_id、title、body、publish_at、expire_at、status。
- notifications：用户通知，字段 tenant_id、user_id（FK users）、type、title、body、read_at、entity_type、entity_id。
- 索引：`(tenant_id, user_id, read_at, created_at)`。生命周期：已读 180 天后归档。

### 3.9 attachments【TENANT_LEVEL】

- 职责：统一附件元数据；文件体存本地卷或 MinIO。
- 字段：tenant_id、bucket、object_key、original_name、content_type、size_bytes bigint、sha256、entity_type、entity_id、uploaded_by、status。
- 唯一：`(tenant_id, sha256, object_key)`。访问必须走授权 URL，不能公开裸路径。

### 3.10 document_sequences【TENANT_LEVEL】

- 职责：单据编号生成。
- 字段：tenant_id、doc_type、period varchar(7) NULL、prefix、next_value bigint、pattern。
- 唯一：`(tenant_id, doc_type, period)` 用 `NULLS NOT DISTINCT` 实现；无期间单据的 period 存空串 `''` 亦可（二选一，推荐 `NULLS NOT DISTINCT`，PostgreSQL 15+ 支持；本基线为 16，可用）。
- 更新使用行锁，避免并发重号。

### 3.11 approval_instances / approval_records【TENANT_LEVEL】

- approval_instances：审批实例。字段 tenant_id、entity_type、entity_id、status、current_node、threshold_amount、started_by、finished_at。
- approval_records：审批记录。字段 tenant_id、instance_id、approver_id、action approve/reject、comment、acted_at。
- 规则：审批流配置可版本化；实例保存当时流程快照。

### 3.12 import_jobs / import_errors【TENANT_LEVEL】

- import_jobs：导入任务。字段 tenant_id、file_name、entity_type、status pending/validated/confirmed/failed/cancelled、total_rows、valid_rows、error_rows、confirmed_at。
- import_errors：行级错误。字段 tenant_id、job_id、row_number、field、error_code、error_message、raw_data jsonb。
- 规则：上传后先校验，确认后才入业务表；临时数据 24 小时清理。

### 3.13 idempotency_records【TENANT_LEVEL】

- 字段：tenant_id、request_key varchar(100)、request_hash、response_status、response_body jsonb、processed_at。
- 唯一：`(tenant_id, request_key)`。用于 POST、成本归集、事件消费。

### 3.14 outbox_events / business_event_logs【IMMUTABLE_FACT】

- outbox_events：事件发件箱。字段 tenant_id、event_type、aggregate_type、aggregate_id、payload jsonb、status pending/published/dead、retry_count（默认 0，仅递增）、available_at（下次可投递时间）、last_error（最近一次失败原因，仅 pending 可写）、claim_token uuid NULL（Round 10 新增，Worker 领取令牌）、lease_until timestamptz NULL（Round 10 新增，领取租约到期时间）。无 published_at 字段——投递成功时间由 status=published 与 updated_at 表达。**R11-B01 触发器修复**：`fn_check_outbox_status_update()` 不再强制所有 pending→pending 必须 retry_count+1，改为区分三类：领取（claim_token 变化、retry_count 不变）放行；投递失败重试（retry_count 递增 +1、claim 清空）放行；非法 pending→pending 拒绝。终态(published/dead)任何 UPDATE 均拒绝。
- business_event_logs：已处理业务事件日志。字段 tenant_id、event_id、consumer、status pending/processed/failed/retrying、error_message、processed_at、retry_count（Round 9 新增，默认 0，仅递增）。
- 唯一：`(event_id, consumer)` 保证消费幂等。

### 3.15 period_closes【PROJECT_LEVEL】

- 职责：项目会计期间关账；**状态机（Round 3 统一）open → closing → closed；closed → reopened（审批）→ closing → closed**（见 08 文档第 5 节）。
- 字段：tenant_id、project_id、period char(7)、status open/closing/closed/reopened、close_request_by、close_approved_by、close_approved_at、reopen_request_by、reopen_approved_by、reopen_approved_at、reopen_reason。
- 唯一：`(tenant_id, project_id, period)`。

## 4. progress 进度域

### 4.1 wbs【PROJECT_LEVEL】

- 职责：WBS 层级和工作包，进度域权威实体。
- 字段：tenant_id、project_id、parent_id uuid NULL、code varchar(100)、name、node_type phase/work_package/task_container、owner_id、planned_start/end、actual_start/end、progress_pct numeric(9,6)、status。
- 外键：`(tenant_id, project_id)` 指向 projects；父节点 `(tenant_id, project_id, parent_id)` 指向同表 `(tenant_id, project_id, id)`；owner `(tenant_id, user_id)`。
- 唯一 `(tenant_id, project_id, code)`；索引 `(tenant_id, project_id, parent_id)`。
- 层级：使用邻接表 + 物化路径 `path ltree [待确认扩展]`。

### 4.2 tasks【PROJECT_LEVEL】

- 职责：工序任务。字段 tenant_id、project_id、wbs_id、code、name、duration_days numeric(10,2)、planned_start、planned_end、actual_start/end、calendar_id、constraint_type、constraint_date、progress_pct、status。
- 外键：`(tenant_id, project_id, wbs_id)` 指向 wbs（防跨项目 WBS）。唯一 `(tenant_id, project_id, code)`；索引 wbs_id、status、planned_start。

### 4.3 task_links【PROJECT_LEVEL】

- 职责：工序逻辑关系。字段 tenant_id、project_id、predecessor_id、successor_id、link_type FS/SS/FF/SF、lag_days numeric(10,2) DEFAULT 0。
- 外键：`(tenant_id, project_id, predecessor_id)` 与 `(tenant_id, project_id, successor_id)` 均指向同项目 tasks（防跨项目关联）。
- 唯一 `(tenant_id, project_id, predecessor_id, successor_id, link_type)`。禁止自关联和循环，应用拓扑校验并加数据库约束辅助。

### 4.4 plan_baselines / baseline_items【PROJECT_LEVEL】

- plan_baselines：基线版本。字段 tenant_id、project_id、version、name、status draft/frozen/superseded、frozen_by、frozen_at。唯一 `(tenant_id, project_id, version)`。
- baseline_items：任务快照。字段 tenant_id、project_id、baseline_id、task_id、wbs_id、plan_start、plan_end、duration、plan_qty、snapshot。外键 `(tenant_id, project_id, baseline_id)` 指向 plan_baselines。
- 规则：冻结后不可更新；变更通过新版本或变更单关联。

### 4.5 weekly_commits【PROJECT_LEVEL】

- 职责：Last Planner 周承诺。字段 tenant_id、project_id、week_start date、task_id、committer_id、status promised/done/blocked/cancelled、block_code、block_reason、committed_qty、completed_qty。
- 唯一 `(tenant_id, project_id, week_start, task_id, committer_id)`。
- 历史周计划不可静默覆盖；取消必须记录原因。

### 4.6 progress_reports【PROJECT_LEVEL】

- 职责：期间进度采集。字段 tenant_id、project_id、period、wbs_id、task_id NULL、report_type percent/quantity、pct、qty、reported_by、reported_at、source manual/import。
- 唯一 `(tenant_id, project_id, period, wbs_id, task_id, source)`；task_id 可空用 `NULLS NOT DISTINCT` 或表达式索引处理。

### 4.7 resource_demands【PROJECT_LEVEL】

- 职责：人/机/材资源需求版本。字段 tenant_id、project_id、baseline_id、task_id、wbs_id、resource_type labor/plant/material、resource_id、uom、demand_date、period_week、qty、source manual/template/norm、version_no、adjustment_reason。
- 索引 `(tenant_id, project_id, resource_type, demand_date)`、`(tenant_id, project_id, task_id, version_no)`。

### 4.8 crews / workforces【TENANT_LEVEL（班组可跨项目）】

- crews：班组。字段 tenant_id、name、leader_id、trade_type、status。
- workforces：人力/工种台账或人员分配。字段 tenant_id、crew_id、trade、headcount、skill_level、entry_date、exit_date。
- 注：实名制人员 SiteWorker 归 logistics；此表表达计划资源，不替代实名。

## 5. cost 成本域

### 5.1 cost_categories【TENANT_LEVEL】

- 职责：人材机管测等成本科目树。字段 tenant_id、parent_id、code、name、category_type labor/material/plant/subcontract/management/provision；status。
- 唯一 `(tenant_id, code)`；父节点 `(tenant_id, parent_id)` 指向同表。

### 5.2 norm_items / norm_prices【TENANT_LEVEL】

- norm_items：定额子目。字段 tenant_id、code、name、uom、labor_content、material_content、plant_content jsonb、status。
- norm_prices：地区/期间价格。字段 tenant_id、norm_item_id、region_code、period、labor_price、material_price、plant_price、adjustment_factor、total_price。
- 唯一 `(tenant_id, norm_item_id, region_code, period)`。金额 numeric，禁止 float。

### 5.3 boq_items / boq_links【PROJECT_LEVEL】

- boq_items：GB 50500 清单五栏表。字段 tenant_id、project_id、code、name、feature、uom、quantity numeric(18,4)、unit_price numeric(18,4)、amount、category_id。
- boq_links【CONNECTION_TABLE】：字段 tenant_id、project_id、boq_item_id、wbs_id、allocation_pct。唯一 `(tenant_id, project_id, boq_item_id, wbs_id)`。
- 校验：同一清单项分摊比例合计为 1。

### 5.4 budgets【PROJECT_LEVEL】

- 职责：WBS × 期间 × 科目的目标成本。
- 字段：tenant_id、project_id、wbs_id、category_id、period、amount、baseline_id、change_order_id NULL、version_no、status。
- 外键：`(tenant_id, project_id, wbs_id)`、`(tenant_id, category_id)`、`(tenant_id, project_id, baseline_id)`。
- 唯一 `(tenant_id, project_id, wbs_id, category_id, period, version_no)`。

### 5.5 actual_costs【IMMUTABLE_FACT】

- 职责：实际成本不可变事实表；**冲正模型见 08 文档第 3/4 节（Round 3 版）**。
- 字段：tenant_id、project_id、period、wbs_id、task_id NULL、category_id、source_type labor/material/plant/subcontract/expense/adjustment、source_id、source_line_id、qty、unit_price、amount、currency、posting_type normal/reversal、reversal_of_id NULL、reversal_request_id NULL、idempotency_key。
- 外键：`(tenant_id, project_id, wbs_id)` 指向 wbs；`(tenant_id, project_id, task_id)` 可空指向 tasks；`(tenant_id, category_id)` 指向 cost_categories；`reversal_of_id` 指向本表 `id`（同租户）。
- **唯一与幂等（Round 3）**：
  - normal 幂等键：`idempotency_key = {source_type}:{source_id}:{source_line_id}:normal`，唯一约束 `UNIQUE (tenant_id, idempotency_key)`。
- reversal 幂等键（Round 8 三层模型）：`idempotency_key = reversal:{request_id}:{line_no}`，唯一约束 `UNIQUE (tenant_id, idempotency_key)`；同一请求同一明细重复提交只生成一条 reversal 事实。
  - 同一来源行可存在多条 reversal（多次部分冲正），各自有独立 `reversal_request_id`。
- **Round 8 统一（B05）**：`reversal_of_id` 用复合外键 `(tenant_id, reversal_of_id)` → `actual_costs (tenant_id, id)`（保证存在且同租户）；同项目/同币种/目标为 normal/禁止冲正 reversal 由触发器 `fn_check_reversal_target` 校验（见 08 §3.3）；`reversal_request_id` 为普通外键列 → `actual_cost_reversal_requests(tenant_id, id)`，**删除 Round 4 部分唯一索引**，幂等由冲正明细行 idempotency_key 承担。
- **Round 5 补充（R5-B05）**：金额/数量方向 CHECK（normal≥0、reversal≤0）；`reversal_amount` 与 `reversed_amount` 为**派生值**（`ABS(amount)` / `SUM(ABS(amount))`），不是真实列；字段定义统一表见 08 §3.1.1。
- 规则：只追加；冲正用负数事实；原事实与冲正事实均不可更新/删除（数据库保护见 04 §5.1.1）。

### 5.5.1 actual_cost_reversal_requests / actual_cost_reversal_request_lines【PROJECT_LEVEL】

- **请求主表**：字段 tenant_id、project_id、request_number、request_id uuid、status pending/completed/failed/cancelled、requested_by、approved_by、requested_at、idempotency_key（`reversal_request:{request_id}`）。
  - 唯一：`(tenant_id, idempotency_key)`。
- **请求明细表**：字段 tenant_id、project_id、request_id、line_no、original_fact_id、reversal_fact_id、reversal_amount numeric(18,2)、reversal_qty numeric(18,4)、idempotency_key（`reversal:{request_id}:{line_no}`）、status pending/completed/cancelled/failed。
  - 外键：`(tenant_id, request_id)` 指向请求主表；`(tenant_id, original_fact_id)` 指向 actual_costs；`(tenant_id, reversal_fact_id)` 指向 actual_costs。
  - 唯一：`(tenant_id, request_id, line_no)`；`(tenant_id, idempotency_key)`。
- 规则：一次请求多行、行级幂等、请求级幂等、并发按 original_fact_id 升序加锁、金额/数量锁内双上限（见 08 §3.8）；PD-06 保持 OPEN。
- **R14-B05 / R15-B05 / R16-B01·B02 不可变、列级授权与双向闭合**：明细表 tenant_id/request_id/line_no/original_fact_id/idempotency_key/project_id 任何 UPDATE 不可变；reversal_fact_id 只允许 NULL→非 NULL 一次回填，回填后禁止改向/清空。对象层 cp_app 仅 `GRANT UPDATE (reversal_fact_id, status)`，cp_worker/cp_audit_ro/PUBLIC 无写权；触发器 `fn_check_reversal_line_alignment` 对全部 UPDATE 生效。
  - **R16-B01 四层双向闭合**：line 与 reversal fact 共享 `idempotency_key`；同一 line 至多一条 fact，同一 fact 只对应一条 line。fact INSERT 时 line 必须存在、`status='pending'`、`reversal_fact_id IS NULL`；line 回填指针时 fact 必须存在且 `reversal_request_id=line.request_id`、`reversal_of_id=line.original_fact_id`、`idempotency_key` 同值、`project_id` 同值。事务 COMMIT 由延迟触发器 `fn_check_reversal_closure()` 重新读取持久化行：fact 存在 ⇔ line 存在、`status='completed'`、`line.reversal_fact_id=fact.id`；pending 且无 fact 合法；pending 已有 fact、completed 无指针、cancelled/failed 持有 fact 均 fail-closed。
  - **R16-B02 金额/数量**：`reversal_amount numeric(18,2)`、`reversal_qty numeric(18,4)` 为正数口径（`CHECK (>0)`）；fact.amount / fact.qty 为负数（沿用 `chk_actual_costs_amount_sign`）；`ABS(fact.amount)=line.reversal_amount`、`ABS(fact.qty)=line.reversal_qty` 在 fact INSERT、line 回填、状态转 completed、COMMIT 四个事件均由触发器校验。已生成 fact 后禁止修改 line 金额/数量；pending→completed 同一语句禁止改金额/数量；终态冻结。
  - **R15-B05 状态机（R16 保留）**：status ∈ pending/completed/cancelled/failed。pending→completed 必须已有 reversal_fact_id 且金额/数量不变；pending→cancelled / pending→failed 必须无 reversal_fact_id；completed/cancelled/failed 为终态，状态、事实指针、reversal_amount、reversal_qty 全部冻结。completed ⇔ reversal_fact_id 非空。
  - **已回填事实的取消**：pending→cancelled 且 reversal_fact_id 非空时 fail-closed 拒绝；取消已生成冲正事实是否必须自动生成反向冲销由业务决定（**PD-18 OPEN**）。
  - **R16-B03 十六项幂等读回**：Round 14 的"九参数已由 SQL 充分证明"与 R15 的"line/fact 读取即充分"均不成立。R16 读回 SQL（04 §6.5）显式绑定本次全部输入，并读取 line、fact、request、original fact；成功必须同时满足 line 存在、fact 存在、`line.status='completed'`、`line.reversal_fact_id=fact.id`、request_id/line_no/original_fact_id/project_id/amount/qty/idempotency_key 一致、fact 的 reversal_request_id/reversal_of_id 一致、fact 金额数量为负且 ABS 一致、posting_type='reversal'、原事实为 normal。任一不成立 → 409，不覆盖、不静默返回；并发唯一性仅由 `UNIQUE (tenant_id, idempotency_key)` 承担。

### 5.6 earned_values【PROJECT_LEVEL】

- 职责：EVM 物化结果。字段 tenant_id、project_id、period、wbs_id、pv、ev、ac、sv、cv、spi、cpi、tcpi、calculation_version、calculated_at。
- 唯一 `(tenant_id, project_id, period, wbs_id, calculation_version)`。可重建，重建必须产生新版本。

### 5.7 cash_flow_plans / payment_records【PROJECT_LEVEL】

- cash_flow_plans：收付款计划。字段 tenant_id、project_id、contract_type、contract_id、direction in/out、planned_date、period、amount、status。
- payment_records：实际收付款。字段 tenant_id、project_id、plan_id NULL、settlement_id NULL、payment_date、amount、bank_ref、status、reconciled_at。

### 5.8 change_orders【PROJECT_LEVEL】

- 职责：变更签证。字段 tenant_id、project_id、doc_number、title、change_type owner/design/site/subcontract；cost_impact、schedule_impact_days、boq_snapshot、status draft/assessing/approved/rejected；approved_at。
- 唯一 `(tenant_id, doc_number)`。审批通过后触发预算和基线新版本。

### 5.9 sub_contracts【PROJECT_LEVEL】

- 职责：分包合同台账。字段 tenant_id、project_id、contractor_supplier_id、contract_no、name、amount、retained_pct、measurement_rule image_progress/quantity/milestone `[待确认]`、status。
- 外键：`(tenant_id, contractor_supplier_id)` 指向同租户 suppliers。

## 6. procurement 采购域

### 6.1 suppliers【TENANT_LEVEL】

- 职责：供应商主数据。字段 tenant_id、code、name、supplier_type material/subcontract/service、qualification jsonb、bank_info jsonb、rating、blacklisted boolean、status。
- 唯一 `(tenant_id, code)`。敏感银行信息仅授权角色可见。

### 6.2 purchase_reqs / purchase_req_lines【PROJECT_LEVEL】

- purchase_reqs：采购需求。字段 tenant_id、project_id、req_number、source auto/manual、demand_id NULL、wbs_id、required_date、status draft/submitted/approved/rejected/converted/closed。外键 `(tenant_id, project_id, wbs_id)` 指向 wbs。
- purchase_req_lines：字段 tenant_id、req_id、material_id、qty、uom、estimated_price、required_date、wbs_id、remark。外键 `(tenant_id, req_id)` 指向同项目 purchase_reqs。

### 6.3 inquiries / inquiry_quotes / award_records【PROJECT_LEVEL】

- inquiries：询价单。字段 tenant_id、project_id、inquiry_number、supplier_ids jsonb、deadline、status draft/invited/quoting/closed/awarded/cancelled。
- inquiry_quotes：报价。字段 tenant_id、inquiry_id、supplier_id、quote_no、total_amount、tax_rate、valid_until、status。外键 `(tenant_id, supplier_id)` 指向同租户 suppliers。
- inquiry_quote_lines：报价行，字段 tenant_id、quote_id、material_id、qty、unit_price、tax_amount。
- award_records：定标记录。字段 tenant_id、inquiry_id、winning_supplier_id、technical_score、commercial_score、decision_reason、approver_id。

### 6.4 purchase_contracts【TENANT_LEVEL】

- 职责：采购合同台账（供应商维度，可跨项目）。字段 tenant_id、contract_number、supplier_id、title、amount、tax_rate、retained_pct、start_date、end_date、status。
- 外键：`(tenant_id, supplier_id)` 指向同租户 suppliers。唯一 `(tenant_id, contract_number)`。

### 6.5 purchase_orders / po_lines【PROJECT_LEVEL】

- purchase_orders：采购订单。字段 tenant_id、project_id、po_number、contract_id NULL、supplier_id、warehouse_id、total_amount、status draft/approved/sent/partially_received/received/closed/cancelled。
- 外键：`(tenant_id, project_id)` 指向 projects；`(tenant_id, supplier_id)` 指向同租户 suppliers；`(tenant_id, warehouse_id)` 指向同租户 warehouses。
- **收货仓归属（Round 5）**：项目仓必须属于采购订单同一项目（触发器 `fn_check_po_warehouse`，见 04 §6.6.5）；公司仓可收货。
- po_lines：订单行。字段 tenant_id、po_id、material_id、wbs_id、qty_ordered、qty_received、uom、unit_price、tax_rate、amount。

### 6.6 goods_receipts / gr_lines【PROJECT_LEVEL】

- goods_receipts：到货验收单。字段 tenant_id、project_id、receipt_number、po_id、booking_id NULL、warehouse_id、received_at、inspector_id、status。外键 `(tenant_id, po_id)` 指向同租户同项目 purchase_orders。
- gr_lines：验收行。字段 tenant_id、receipt_id、po_line_id、qty_delivered、qty_accepted、qty_rejected、reject_reason、batch_no、expiry_date NULL。
- 规则：合格数量触发入库；不合格走退货或隔离。

### 6.7 settlements / payment_requests【PROJECT_LEVEL】

- settlements：三单匹配/对账。字段 tenant_id、project_id、settlement_number、supplier_id、contract_id、po_id、receipt_ids jsonb、invoice_no、matched_amount、difference_amount、status。
- payment_requests：付款申请。字段 tenant_id、settlement_id、amount、planned_payment_date、approval_status、paid_status。

## 7. material 物料域

### 7.1 materials【TENANT_LEVEL】

- 职责：物料主数据。字段 tenant_id、code、name、spec、category、base_uom、budget_price、standard_loss_pct、tax_rate、status。
- 唯一 `(tenant_id, code)`。

### 7.2 material_uom_conversions【TENANT_LEVEL】

- 职责：单位换算。字段 tenant_id、material_id、from_uom、to_uom、factor numeric(18,8)。唯一 `(tenant_id, material_id, from_uom, to_uom)`。

### 7.3 warehouses【TENANT_LEVEL（唯一分类）】

- 职责：公司仓/项目仓。字段 tenant_id、code、name、warehouse_type company/project、project_id NULL、manager_id、location、status。
- **规则（Round 4，R4-I01）**：warehouse_type=company 时 project_id 必须为 NULL；=project 时 project_id 必填且指向同租户 projects（CHECK 约束）。公司仓为租户级共享，可被任意项目领料；项目仓仅服务该项目。
- 唯一 `(tenant_id, code)`。
  - 外键：`(tenant_id, project_id)` 指向 projects（项目仓时非空）。

### 7.4 stock_batches【PROJECT_LEVEL】

- 职责：批次库存余额。字段 tenant_id、project_id、warehouse_id、material_id、batch_no、quantity_on_hand、quantity_reserved、quantity_frozen、unit_cost、receipt_line_id、status。
- 外键：`(tenant_id, warehouse_id)` 指向 warehouses `(tenant_id, id)`。
- **项目归属（Round 4）**：project_id 必填且 = 所属仓库的 project_id（公司仓批次由业务显式指定项目）；触发器校验（04 §6.6）。
- 唯一 `(tenant_id, project_id, warehouse_id, material_id, batch_no)`。可用量=on_hand-reserved-frozen，不允许负数。

### 7.5 stock_moves【IMMUTABLE_FACT】

- 职责：不可变库存流水。字段 tenant_id、project_id、move_number、warehouse_id、material_id、batch_id、move_type in/out/adjust/transfer_out/transfer_in/return/waste；direction sign；quantity、unit_cost、wbs_id、task_id、source_type、source_id、source_line_id、transfer_execution_id NULL、transfer_line_key NULL、posted_at。
- 外键：`(tenant_id, batch_id)` 指向 stock_batches `(tenant_id, id)`。
- **项目归属（Round 7）**：project_id 必须 = 所属 batch 的 project_id；**调拨配对流水** `move_type IN ('transfer_out','transfer_in')`，字段 `transfer_execution_id`、`transfer_line_key`（'out'/'in'）关联同一执行记录；外键 `(tenant_id, transfer_execution_id)` 指向 stock_transfer_executions；触发器完整校验（04 §6.6.5 T4）。
- 唯一 `(tenant_id, move_number)`；来源单据幂等键 `(tenant_id, source_type, source_id, source_line_id, move_type)`。不可变：禁止 UPDATE/DELETE（04 §5.1.1）。

### 7.5.1 stock_transfers【TENANT_LEVEL】

- 职责：跨仓库/跨项目调拨单（**Round 6：调拨单无单一归属项目，为租户级单据**）；一张调拨单 + 多条调拨明细，生成配对库存流水。
- 字段：tenant_id、transfer_number、status draft/approved/executed/cancelled、source_warehouse_id、target_warehouse_id、source_project_id、target_project_id、approved_by、approved_at、executed_at、created_by、created_at、updated_at。
- 外键：`(tenant_id, source_warehouse_id)`、`(tenant_id, target_warehouse_id)` 指向同租户 warehouses；`(tenant_id, source_project_id)`、`(tenant_id, target_project_id)` 指向 projects。
- 唯一：`(tenant_id, transfer_number)`。
- 规则：跨项目调拨必须审批；同租户约束由复合外键保证；调拨不产生项目成本；数量由调拨明细承载（**无 qty 字段**）；两条流水同事务（04 §6.6.4）。
- **R14-I02 / R15-I01 字段冻结与端点变更授权**：tenant_id、transfer_number 全状态不可变；source_project_id/target_project_id/source_warehouse_id/target_warehouse_id 仅 `draft→draft` 的纯草稿更新可改，进入 approved 即冻结，executed/cancelled 终态整行业务字段冻结（触发器 `fn_check_transfer_header_freeze`）；状态机 draft→approved→executed、任意非终态→cancelled，禁止回退/互跳。
  - **R15-I01 更正**：Round 14 声称"RLS WITH CHECK 可阻止第三项目改写"是错误结论。`stock_transfers_update` 的 USING/WITH CHECK 是 OR（来源或目标任一在范围），且 WITH CHECK 看不到 OLD；U1 仅属 P1 时把 P1→P2 的 target_project_id 改成 P3，NEW.source_project_id 仍为 P1，OR 条件仍成立。端点变更必须由触发器独立判定：变更前后两端项目必须全部落入调用者已验证项目范围（`fn_current_project_scope()`，R16 起不再读 `app.project_scope`；或公司管理员），且只允许 draft→draft、且该调拨不存在任何执行记录；项目仓必须属于对应项目。
  - 单侧成员可在 INSERT 发起跨项目调拨（发起申请），但不能修改已存在单据的任一端点；状态推进/取消（不改端点）仍按 RLS 参与方 OR 放行。单侧成员修改本端字段是否允许，PD-16 OPEN（当前 fail-closed 禁止）。

### 7.5.2 stock_transfer_lines【TENANT_LEVEL】

- 职责：调拨明细（行级项目由批次表达）。
- 字段：tenant_id、transfer_id、line_no、source_batch_id、target_batch_id NULL（执行时自动创建或预置）、material_id、quantity numeric(18,4)、unit_cost numeric(18,4) NULL、source_line_id、status pending/executed/cancelled。
- 外键：`(tenant_id, transfer_id)` 指向 stock_transfers；`(tenant_id, source_batch_id)` 指向 stock_batches；`(tenant_id, material_id)` 指向 materials。
- 唯一：`(tenant_id, transfer_id, line_no)`。
- **Round 10 新增**：`UNIQUE (tenant_id, transfer_id, id)`，供执行记录复合 FK 引用，证明 execution 引用的明细属于同一调拨单。
- **Round 7 修正**：`target_batch_id` NULL 仅允许 pending 状态（触发器 `fn_check_transfer_line`）；执行时自动创建并回填（继承物料/成本/目标项目）；`(tenant_id, target_batch_id)` 外键在非空时生效；执行后禁止修改数量与批次；配对流水由执行记录保证（04 §6.6.4/§6.6.5）。
- **R14-I02 / R15-I03 状态化冻结与库存事实原子一致性**：tenant_id/transfer_id/idempotency_key 全状态不可变；INSERT 必须以 pending 起步，且只能在表头 status='draft' 时新增；status 仅允许 pending→executed、pending→cancelled 单向迁移，且**状态迁移语句不得同时修改任何业务字段**（quantity/source_batch_id/target_batch_id/material_id/unit_cost/source_line_id/line_no）；executed/cancelled 行整行业务字段冻结。pending 阶段的最终确认（数量/目标批次/物料/成本）必须先以独立 UPDATE 完成。
  - **R15-I03 更正**：Round 14 声称"pending→executed 状态迁移已经完整冻结"是错误结论。R14 允许在 `UPDATE ... SET status='executed', quantity=...` 的同一条语句里改数量/批次，且没有任何约束要求 executed 明细必须存在 completed execution 与一出一入流水，导致"明细已执行但库存事实不存在"。
  - **唯一合法时序**：锁调拨单(approved)→锁明细(pending)→pending 状态完成最终确认→插入 execution(pending)→插入 out/in 流水→execution=completed→**单独** UPDATE 明细 status=executed→全部明细终态后表头=executed→提交。
  - **提交边界双向闭合**：延迟触发器 `fn_check_stl_execution_consistency` 要求 executed 明细恰好一条 completed execution、恰好一出一入、target_batch_id 非空；pending 明细零 pending/completed execution、零流水；cancelled 明细零流水。T7 `fn_check_execution_completion` 反向要求 completed execution 的明细已 executed，且 out/in 的批次/物料/数量/项目与明细最终值一致。部分唯一索引 `uq_ste_completed_per_line` 保证同一明细至多一条 completed execution（并发第二事务 23505 回滚）。
  - 表头取消：存在已执行明细/已完成执行记录/库存流水时拒绝；表头置 executed：存在 pending 明细则拒绝，且至少一条 executed 明细。表头 executed 的推进时机（全部明细终态）作为 fail-closed 约束，PD-17 OPEN。

### 7.5.3 stock_transfer_executions【TENANT_LEVEL】

- 职责：调拨执行记录（**Round 8 方案 A 修正版**：执行状态唯一权威，**不持有流水 ID**，消除与 stock_moves 的循环引用）。
- 字段：tenant_id、transfer_id、transfer_line_id、execution_number、idempotency_key、status pending/completed/cancelled、executed_at、executed_by、created_at、updated_at。
- 外键：`(tenant_id, transfer_id)` 指向 stock_transfers；**R10-I01-A 复合外键** `(tenant_id, transfer_id, transfer_line_id)` → `stock_transfer_lines (tenant_id, transfer_id, id)`，数据库层强制 execution.transfer_id = line.transfer_id，防止跨调拨单引用。
- 唯一：`(tenant_id, idempotency_key)`；**R15-I03 新增**部分唯一索引 `uq_ste_completed_per_line (tenant_id, transfer_line_id) WHERE status='completed'`，保证同一明细至多一条 completed execution（并发第二事务 23505 回滚）。部分唯一索引不是 FK 目标，不进入 04 §6.5 被引用唯一键清单。
- 规则：completed 由调拨执行事务置位（触发器 `fn_check_execution_status`）；流水 `(tenant_id, transfer_execution_id, transfer_line_key)` 唯一 + DEFERRABLE 约束触发器保证 out/in 恰好一对（04 §6.6.4/§6.6.5）。
- **R14-I02 / R15-I03 INSERT/UPDATE 状态机**：触发器区分 TG_OP——INSERT 必须 `status='pending'`、tenant_id/transfer_id/transfer_line_id/idempotency_key 非空，且明细必须 pending、调拨单必须 approved；**跨项目调拨（source_project_id≠target_project_id）还要求调用者同时具备来源与目标项目范围（或公司管理员）**，防止单侧成员发起→自行审批→自行执行；**禁止直接 INSERT completed/cancelled**；UPDATE 仅允许 pending→completed、pending→cancelled，completed/cancelled 为终态整行冻结；tenant_id/transfer_id/transfer_line_id/idempotency_key 任何 UPDATE 不可变。

### 7.6 material_issues / material_issue_lines【PROJECT_LEVEL】

- material_issues：领料单。字段 tenant_id、project_id、issue_number、warehouse_id、wbs_id、task_id、applicant_id、approver_id、status draft/submitted/approved/issued/returned/cancelled。
- 外键：`(tenant_id, warehouse_id)` 指向 warehouses `(tenant_id, id)`；`(tenant_id, project_id, wbs_id)` 指向 wbs。
- **仓库归属（Round 5）**：issue.project_id 决定成本归属；出库仓库允许公司仓或该项目仓（项目仓必须属于 issue 的项目，触发器校验）。
- material_issue_lines：领料行。字段 tenant_id、issue_id、material_id、batch_id、qty_requested、qty_issued、uom、purpose。
- **行级归属（Round 5）**：`(tenant_id, issue_id)` 指向 material_issues；`(tenant_id, batch_id)` 指向 stock_batches；触发器 `fn_check_issue_line` 校验：批次=领料单仓库、材料=批次材料、批次项目=领料单项目（04 §6.6.5 T3）。

### 7.7 waste_reports【PROJECT_LEVEL】

- 职责：损耗分析。字段 tenant_id、project_id、period、wbs_id、material_id、theoretical_qty、actual_qty、loss_qty、loss_pct、threshold_pct、alert_status。

## 8. logistics 后勤域

### 8.1 plants【TENANT_LEVEL】

- 职责：机械主数据唯一权威。字段 tenant_id、code、name、model、ownership owned/leased、supplier_id NULL、hourly_rate、shift_rate、status available/in_use/maintenance/retired。
- 唯一 `(tenant_id, code)`。

### 8.2 plant_hours【PROJECT_LEVEL】

- 职责：台班记录。字段 tenant_id、project_id、sheet_number、plant_id、wbs_id、task_id、work_date、hours、shifts、fuel_qty、unit_rate、amount、operator_id、status draft/posted/reversed。
- 外键：`(tenant_id, plant_id)` 指向 plants `(tenant_id, id)`（plants 为 TENANT_LEVEL 公司级机械主数据，跨项目共享）；`(tenant_id, project_id, wbs_id)` 指向 wbs。
- **项目归属约束（Round 4）**：plant_hours.project_id 记录机械被使用时的归属项目，由业务写入并通过 RLS 校验；plants 本身不分项目，跨项目共享由 plant_hours.project_id 表达。
- 规则：posted 后发布事件；更正用 reversal 单据。

### 8.3 delivery_bookings / yard_slots【PROJECT_LEVEL】

- delivery_bookings：到货预约。字段 tenant_id、project_id、po_id、supplier_id、vehicle_no、driver_name、driver_phone、booking_start、booking_end、slot_id、status waiting/approved/released/unloaded/cancelled。
- yard_slots：卸货区/堆场。字段 tenant_id、project_id、code、name、capacity、status。

### 8.4 camps / camp_rooms / occupancies【TENANT_LEVEL】

- camps：营地。字段 tenant_id、name、location、manager_id、status。
- camp_rooms：房间。字段 tenant_id、camp_id、room_no、capacity、gender_restriction、status。
- occupancies：入住记录。字段 tenant_id、room_id、site_worker_id、check_in、check_out、utility_fee。

### 8.5 site_workers / site_worker_dailies【TENANT_LEVEL】

- site_workers：实名制人员。字段 tenant_id、real_name、id_type、id_no_encrypted、trade、certificate_expiry、health_check_expiry、entry_date、exit_date、status。
- site_worker_dailies：每日考勤。字段 tenant_id、worker_id、work_date、attendance in/out/absent/leave、crew_id、temperature、checked_at。
- 唯一 `(tenant_id, worker_id, work_date)`。

### 8.6 site_diaries【PROJECT_LEVEL】

- 职责：施工日志。字段 tenant_id、project_id、diary_date、weather jsonb、worker_count、plant_summary jsonb、completion_summary、safety_event、diarist_id、status draft/submitted/confirmed。
- 唯一 `(tenant_id, project_id, diary_date)`。附件通过 attachments 关联。

## 9. 实体关系摘要

```mermaid
erDiagram
  companies ||--o{ projects : owns
  project_groups ||--o{ projects : groups
  projects ||--o{ project_teams : has
  users ||--o{ project_teams : joins
  projects ||--o{ wbs : contains
  wbs ||--o{ tasks : breaks_into
  tasks ||--o{ task_links : links
  tasks ||--o{ resource_demands : demands
  wbs ||--o{ budgets : plans
  wbs ||--o{ actual_costs : collects
  wbs ||--o{ earned_values : measures
  resource_demands ||--o{ purchase_reqs : triggers
  suppliers ||--o{ purchase_orders : supplies
  purchase_orders ||--o{ po_lines : contains
  po_lines ||--o{ gr_lines : receives
  gr_lines ||--o{ stock_batches : creates
  stock_batches ||--o{ stock_moves : moves
  stock_moves ||--o{ actual_costs : cost_event
  plants ||--o{ plant_hours : records
  plant_hours ||--o{ actual_costs : cost_event
```

## 10. 被引用表唯一键总表（Round 3，I05）

所有被其他表复合外键引用的表，必须存在匹配唯一键。总表如下（与 04 §6.5 一致）：

| 表 | 引用键 | 说明 |
|---|---|---|
| users | UNIQUE (tenant_id, id) | 供 projects/project_teams/user_roles/wbs 引用 |
| roles | UNIQUE (tenant_id, id) | 供 user_roles/role_permissions 引用（`project_teams` 不引用，D-10 方案 A） |
| project_groups | UNIQUE (tenant_id, id) | 供 projects 引用 |
| projects | UNIQUE (tenant_id, project_id) | project_id 为生成列（=id），供 wbs/plan_baselines/项目级引用 |
| suppliers | UNIQUE (tenant_id, id) | 供 purchase_orders/inquiry_quotes/sub_contracts 引用 |
| warehouses | UNIQUE (tenant_id, id) | 供 purchase_orders/stock_batches/material_issues 引用 |
| materials | UNIQUE (tenant_id, id) | 供 stock_batches/po_lines 等引用 |
| plants | UNIQUE (tenant_id, id) | 供 plant_hours 引用 |
| cost_categories | UNIQUE (tenant_id, id) | 供 budgets/actual_costs/boq_items 引用 |
| permissions | PRIMARY KEY (id) | GLOBAL_REFERENCE，供 role_permissions 引用 |
| wbs | UNIQUE (tenant_id, project_id, id) | 供 tasks/budgets/actual_costs/material_issues 引用 |
| tasks | UNIQUE (tenant_id, project_id, id) | 供 task_links/actual_costs 引用 |
| plan_baselines | UNIQUE (tenant_id, project_id, id) | 供 baseline_items/budgets 引用 |
| purchase_orders | UNIQUE (tenant_id, id) | 供 goods_receipts/po_lines 引用 |
| stock_batches | UNIQUE (tenant_id, id) | 供 stock_moves/material_issue_lines 引用 |
| material_issues | UNIQUE (tenant_id, id) | 供 material_issue_lines 引用 |
| material_issue_lines | UNIQUE (tenant_id, id) | 供库存流水来源行引用（如需） |
| stock_transfers | UNIQUE (tenant_id, id) | 供 stock_transfer_lines 引用 |
| stock_transfer_lines | UNIQUE (tenant_id, id) | 供 stock_moves（transfer_line_id）引用 |
| stock_transfer_lines | UNIQUE (tenant_id, transfer_id, id) | 供 stock_transfer_executions 复合 FK 引用（R10-I01-A） |
| actual_cost_reversal_requests | UNIQUE (tenant_id, id) | 供 actual_costs.reversal_request_id 与明细 request_id 引用 |
| actual_costs | UNIQUE (tenant_id, id) | R13 U-01 补登：供 reversal_of_id 自引用 FK、request_line.original_fact_id / reversal_fact_id 复合 FK 引用；单列 PK(id) 不能作为两列复合 FK 目标，实施期须显式创建该唯一索引 |
| stock_transfer_executions | UNIQUE (tenant_id, id) | 供 stock_moves（transfer_execution_id）引用 |

> 各表定义处已同步声明；实施阶段 Alembic 必须逐表校验目标唯一键存在后再建复合外键。

## 11. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | 通用字段模板区分表类型；新增表类型总表；逐表标注类型；修订 companies/users/project_teams/user_roles/actual_costs/document_sequences/period_closes/warehouses 等；统一幂等约束 | BLOCKER-01/02/04/06；ISSUE-03/04/07 | ACCEPTED（负责人指定模型）；PROPOSAL（未指定细节） |
| 2026-12-06 | P0-B Design Review Round 3 | 表类型唯一分类（warehouses/camps/occupancies 等）；users 修订为 P0 仅 internal + supplier_id P3 生命周期；projects 增加 project_id 生成列；project_teams 部分唯一索引（I03）；新增 3.6.1 user_roles 有效任职触发器约束（I04）；actual_costs 冲正幂等模型（B05）；period_closes 状态机统一（B06）；新增被引用表唯一键总表（I05） | R3-B01/B03/B04/B05/B06；R3-I03/I04/I05 | ACCEPTED（规则统一）；PROPOSAL（触发器等实现细节） |
