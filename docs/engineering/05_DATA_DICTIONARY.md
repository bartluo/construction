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
| warehouses | TENANT_LEVEL 或 PROJECT_LEVEL | 否 | 公司仓无，项目仓必填 |
| stock_batches / stock_moves / material_issues / issue_lines / waste_reports | PROJECT_LEVEL | 否 | 否 |
| plants | TENANT_LEVEL | 否 | 无 |
| plant_hours / delivery_bookings / yard_slots / site_diaries | PROJECT_LEVEL | 否 | 否 |
| camps / camp_rooms / site_workers / site_worker_dailies | TENANT_LEVEL | 否 | 可空（营地/人员可按项目挂接） |
| occupancies | TENANT_LEVEL | 否 | 可空 |

## 3. core 基础与平台支撑

### 3.1 companies【TENANT_ROOT】

- 职责：唯一租户根表；`id` 即 `tenant_id`。
- 主键：id。**自身不设置 tenant_id，不设置 project_id**。
- 核心字段：name varchar(200) NOT NULL；short_name varchar(50) NULL；status varchar(20) NOT NULL DEFAULT 'active'；tax_no varchar(50) NULL；contact_name varchar(100) NULL；contact_phone varchar(30) NULL。
- 唯一：`name` 全局唯一；`tax_no` 可空唯一（PostgreSQL 允许 NULL 多行，同一税号不可重复）。**不再使用 `uk_companies_tax_no(tenant_id?)` 歧义写法**。
- 审计：创建和停用入 AuditLog。生命周期：active/suspended/closed，不物理删除。

### 3.2 users【TENANT_LEVEL】

- 职责：内部用户与外部供应商用户统一账号，按创建公司归租户。
- 核心字段：tenant_id uuid NOT NULL（FK companies.id）；email varchar(255) NOT NULL；phone varchar(30) NULL；display_name varchar(100) NOT NULL；user_type varchar(20) NOT NULL CHECK internal/supplier；supplier_id uuid NULL（仅 supplier 类型，FK suppliers）；status varchar(20) NOT NULL；last_login_at timestamptz NULL；password_hash varchar(255) NULL。
- 外键：`(tenant_id)`、`(tenant_id, supplier_id)` 指向同租户 suppliers（供应商用户与供应商必须同租户）。
- 唯一：`(tenant_id, email)`。
- 敏感：手机号、证件、密码哈希脱敏展示；供应商 Magic Link token 不落长期明文。

### 3.3 roles / permissions / role_permissions / user_roles

- **roles**【TENANT_LEVEL】：角色定义。字段 code varchar(50)、name、scope_type company/project/supplier、status。唯一 `(tenant_id, code)`；内置角色由各租户初始化时复制，不跨租户共享。
- **permissions**【GLOBAL_REFERENCE】：权限点，全局共享，`code` 全局唯一，不按租户复制。字段 code（`module:resource:action`，见 06 文档）、module、resource、action、name、status。命名示例：`cost:actual_cost:post`、`cost:period:close`。
- **role_permissions**【CONNECTION_TABLE】：字段 tenant_id、role_id（FK 本租户 roles）、permission_id（FK 全局 permissions），联合主键 `(tenant_id, role_id, permission_id)`。复合外键 `(tenant_id, role_id)` 指向 roles。
- **user_roles**【CONNECTION_TABLE】：**角色授权记录**。字段 tenant_id、user_id、role_id、project_id NULL（公司角色为 NULL，项目角色必填）、supplier_id NULL（供应商角色绑定）、scope_start/scope_end、granted_by、revoked_at。唯一 `(tenant_id, user_id, role_id, project_id, supplier_id)` 中可空列用 `NULLS NOT DISTINCT` 处理。
- 规则：公司角色和项目角色用 scope_type 区分；用户可跨项目任职；供应商角色仅能绑定 supplier_id。**user_roles 与 project_teams 职责分工见 06 文档第 2 节（唯一权威规则）**。

### 3.4 project_groups【TENANT_LEVEL】

- 职责：项目群。**PROPOSAL：MVP 保留实体但不做跨项目 CPM**。
- 字段：tenant_id NOT NULL、code、name、manager_id、status、description。
- 外键：`(tenant_id)`、`(tenant_id, manager_id)` 指向同租户 users。唯一 `(tenant_id, code)`。
- 待确认：项目群是否只是分组，还是承担独立考核和资源冲突管理（OPEN，见 P0_B_OPEN_DECISIONS）。

### 3.5 projects【PROJECT_LEVEL】

- 职责：项目主数据和统一项目身份；**project_id = id，且必须与 tenant_id 一起作为复合键暴露**。
- 字段：id、tenant_id NOT NULL、group_id uuid NULL、code varchar(50) NOT NULL、name varchar(200) NOT NULL、location varchar(255)、status varchar(20)、contract_amount numeric(18,2)、start_date date、planned_end_date date、actual_end_date date、project_manager_id uuid NOT NULL。
- 外键：`(tenant_id, group_id)` 指向 project_groups；`(tenant_id, project_manager_id)` 指向同租户 users。
- 唯一：`(tenant_id, code)`；`UNIQUE (tenant_id, id)` 供复合外键引用。
- 状态：planning/active/suspended/completed/closed。

### 3.6 project_teams【CONNECTION_TABLE】

- 职责：**项目任职/成员关系权威记录**（谁在哪个项目任职）。
- 字段：tenant_id、project_id、user_id、joined_at、left_at、is_owner boolean。
- 外键：`(tenant_id, project_id)` 指向 projects；`(tenant_id, user_id)` 指向 users。
- 唯一：`(tenant_id, project_id, user_id)`（一名用户在一个项目只有一条任职记录；角色授权在 user_roles 中表达）。
- 生命周期：离项保留历史记录（left_at 非空），不删除。用户离开项目后，对应项目角色的 user_roles 由撤销流程终止（见 06 文档）。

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

- outbox_events：事件发件箱。字段 tenant_id、event_type、aggregate_type、aggregate_id、payload jsonb、status pending/published/dead、retry_count、available_at。
- business_event_logs：已处理业务事件日志。字段 tenant_id、event_id、consumer、status、error_message、processed_at。
- 唯一：`(event_id, consumer)` 保证消费幂等。

### 3.15 period_closes【PROJECT_LEVEL】

- 职责：项目会计期间关账；**状态机统一为 open → closing → closed，reopened 仅由审批触发**（见 08 文档）。
- 字段：tenant_id、project_id、period char(7)、status open/closing/closed/reopened、closed_by、closed_at、reopen_reason、reopen_approved_by。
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

- 职责：实际成本不可变事实表；**多行幂等模型见 08 文档第 3 节**。
- 字段：tenant_id、project_id、period、wbs_id、task_id NULL、category_id、source_type labor/material/plant/subcontract/expense/adjustment、source_id、source_line_id、qty、unit_price、amount、currency、posting_type normal/reversal、reversal_of_id NULL、reversal_amount、idempotency_key。
- 外键：`(tenant_id, project_id, wbs_id)` 指向 wbs；`(tenant_id, project_id, task_id)` 可空指向 tasks；`(tenant_id, category_id)` 指向 cost_categories；`reversal_of_id` 指向本表 `id`（同租户）。
- 唯一：`UNIQUE (tenant_id, idempotency_key)`（**唯一幂等约束**）。**删除原 `(source_type, source_id, posting_type)` 唯一约束**（它不允许同一来源多行）。
- 规则：只追加；冲正用负数事实；同一来源单据可有多行，每行独立生成事实，幂等键区分行。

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

### 7.3 warehouses【TENANT_LEVEL 或 PROJECT_LEVEL】

- 职责：公司仓/项目仓。字段 tenant_id、code、name、warehouse_type company/project、project_id NULL、manager_id、location、status。
- 规则：warehouse_type=company 时 project_id 必须为 NULL；=project 时 project_id 必填（CHECK 约束）。
- 唯一 `(tenant_id, code)`。

### 7.4 stock_batches【PROJECT_LEVEL】

- 职责：批次库存余额。字段 tenant_id、project_id、warehouse_id、material_id、batch_no、quantity_on_hand、quantity_reserved、quantity_frozen、unit_cost、receipt_line_id、status。
- 唯一 `(tenant_id, project_id, warehouse_id, material_id, batch_no)`。可用量=on_hand-reserved-frozen，不允许负数。

### 7.5 stock_moves【IMMUTABLE_FACT】

- 职责：不可变库存流水。字段 tenant_id、project_id、move_number、warehouse_id、material_id、batch_id、move_type in/out/adjust/transfer/return/waste；direction sign；quantity、unit_cost、wbs_id、task_id、source_type、source_id、source_line_id、posted_at。
- 唯一 `(tenant_id, move_number)`；来源单据幂等键 `(tenant_id, source_type, source_id, source_line_id, move_type)`。

### 7.6 material_issues / material_issue_lines【PROJECT_LEVEL】

- material_issues：领料单。字段 tenant_id、project_id、issue_number、warehouse_id、wbs_id、task_id、applicant_id、approver_id、status draft/submitted/approved/issued/returned/cancelled。
- material_issue_lines：领料行。字段 tenant_id、issue_id、material_id、batch_id、qty_requested、qty_issued、uom、purpose。

### 7.7 waste_reports【PROJECT_LEVEL】

- 职责：损耗分析。字段 tenant_id、project_id、period、wbs_id、material_id、theoretical_qty、actual_qty、loss_qty、loss_pct、threshold_pct、alert_status。

## 8. logistics 后勤域

### 8.1 plants【TENANT_LEVEL】

- 职责：机械主数据唯一权威。字段 tenant_id、code、name、model、ownership owned/leased、supplier_id NULL、hourly_rate、shift_rate、status available/in_use/maintenance/retired。
- 唯一 `(tenant_id, code)`。

### 8.2 plant_hours【PROJECT_LEVEL】

- 职责：台班记录。字段 tenant_id、project_id、sheet_number、plant_id、wbs_id、task_id、work_date、hours、shifts、fuel_qty、unit_rate、amount、operator_id、status draft/posted/reversed。
- 外键：`(tenant_id, project_id, plant_id)` 指向 plants（plants 为 TENANT_LEVEL，跨项目共享但成本归集限定项目）；`(tenant_id, project_id, wbs_id)` 指向 wbs。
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

## 10. Revision History

| 日期 | 原因 | 内容 | 对应 BLOCKER/ISSUE | 决策状态 |
|---|---|---|---|---|
| 2026-12-06 | P0-B Design Review | 通用字段模板区分表类型；新增表类型总表；逐表标注类型；修订 companies/users/project_teams/user_roles/actual_costs/document_sequences/period_closes/warehouses 等；统一幂等约束 | BLOCKER-01/02/04/06；ISSUE-03/04/07 | ACCEPTED（负责人指定模型）；PROPOSAL（未指定细节） |
