# 完整数据字典

> 状态：Stage 0 逻辑数据字典，不是 DDL，也未创建数据库表。未确认字段标注 `[待确认]`。

## 1. 通用字段

除连接表和不可变事件外，业务表默认包含以下字段：

| 字段 | 类型 | NULL | 说明 |
|---|---|---:|---|
| id | uuid | 否 | 主键，建议 UUID v7 |
| tenant_id | uuid | 否 | 公司租户，外键 companies.id |
| project_id | uuid | 是 | 项目级表必填，公司级表为空 |
| created_at | timestamptz | 否 | 创建时间 |
| updated_at | timestamptz | 否 | 更新时间 |
| created_by | uuid | 否 | 创建人 |
| updated_by | uuid | 否 | 更新人 |
| deleted_at | timestamptz | 是 | 主数据软删除；事实表不用 |
| version | integer | 否 | 乐观锁版本 |
| snapshot | jsonb | 是 | 跨模块历史快照 |

通用索引：外键索引、`(tenant_id, project_id)`、`(tenant_id, status)`、`(tenant_id, doc_number)`。事实表追加期间和 WBS 索引。

## 2. core 基础与平台支撑

### 2.1 companies

- 职责：租户/施工企业主数据。
- 主键：id。归属：租户自身，无 project_id。
- 核心字段：name varchar(200) NOT NULL；short_name varchar(50) NULL；status varchar(20) NOT NULL DEFAULT 'active'；tax_no varchar(50) NULL；contact_name varchar(100) NULL；contact_phone varchar(30) NULL。
- 唯一：`uk_companies_tax_no(tenant_id?)` 实际为 tax_no 可空唯一；name 全局唯一。
- 审计：创建和停用入 AuditLog。生命周期：active/suspended/closed，不物理删除。

### 2.2 users

- 职责：内部用户与外部供应商用户统一账号。
- 核心字段：email varchar(255) NOT NULL；phone varchar(30) NULL；display_name varchar(100) NOT NULL；user_type varchar(20) NOT NULL CHECK internal/supplier；supplier_id uuid NULL；status varchar(20) NOT NULL；last_login_at timestamptz NULL；password_hash varchar(255) NULL。
- 外键：tenant_id、supplier_id。唯一：`(tenant_id,email)`。
- 敏感：手机号、证件、密码哈希脱敏展示；供应商 Magic Link token 不落长期明文。

### 2.3 roles / permissions / role_permissions / user_roles

- roles：角色定义。字段 code varchar(50)、name、scope_type company/project/supplier、status。唯一 `(tenant_id,code)`。
- permissions：权限点。字段 code 如 `cost:actual:create`、module、action、name。全局唯一 code。
- role_permissions：角色权限连接表，字段 role_id、permission_id，联合主键。
- user_roles：用户任职/授权。字段 user_id、role_id、project_id NULL、scope_start/scope_end。索引 `(user_id,project_id)`。
- 规则：公司角色和项目角色用 scope_type 区分；用户可跨项目任职；供应商角色仅能绑定 supplier_id。

### 2.4 project_groups

- 职责：项目群。**PROPOSAL：MVP 保留实体但不做跨项目 CPM**。
- 字段：code、name、manager_id、status、description。
- 外键：tenant_id、manager_id。唯一 `(tenant_id,code)`。
- 待确认：项目群是否只是分组，还是承担独立考核和资源冲突管理。

### 2.5 projects

- 职责：项目主数据和统一项目身份。
- 字段：group_id uuid NULL；code varchar(50) NOT NULL；name varchar(200) NOT NULL；location varchar(255)；status varchar(20)；contract_amount numeric(18,2)；start_date date；planned_end_date date；actual_end_date date；project_manager_id uuid。
- 外键：tenant_id、group_id、project_manager_id。唯一 `(tenant_id,code)`。
- 状态：planning/active/suspended/completed/closed。

### 2.6 project_teams

- 职责：项目成员和项目角色。
- 字段：project_id、user_id、role_id、joined_at、left_at、is_owner boolean。
- 唯一：`(tenant_id,project_id,user_id,role_id)`。
- 生命周期：离项保留历史记录，不删除。

### 2.7 audit_logs

- 职责：防篡改操作审计。
- 字段：actor_id、module、entity_type、entity_id、action、before_data jsonb、after_data jsonb、request_id、ip inet、user_agent、occurred_at。
- 索引：`(tenant_id,occurred_at)`、`(entity_type,entity_id)`、`(actor_id,occurred_at)`。
- 规则：只追加；应用不提供 update/delete 接口。

### 2.8 notices / notifications

- notices：站内公告，字段 title、body、publish_at、expire_at、status。
- notifications：用户通知，字段 user_id、type、title、body、read_at、entity_type、entity_id。
- 索引：`(user_id,read_at,created_at)`。生命周期：已读 180 天后归档。

### 2.9 attachments

- 职责：统一附件元数据；文件体存本地卷或 MinIO。
- 字段：bucket、object_key、original_name、content_type、size_bytes bigint、sha256、entity_type、entity_id、uploaded_by、status。
- 唯一：`(tenant_id,sha256,object_key)`。访问必须走授权 URL，不能公开裸路径。

### 2.10 document_sequences

- 职责：单据编号生成。
- 字段：doc_type、period varchar(7) NULL、prefix、next_value bigint、pattern。
- 唯一：`(tenant_id,doc_type,period)`。更新使用行锁，避免并发重号。

### 2.11 approval_instances / approval_records

- approval_instances：审批实例。字段 entity_type、entity_id、status、current_node、threshold_amount、started_by、finished_at。
- approval_records：审批记录。字段 instance_id、approver_id、action approve/reject、comment、acted_at。
- 规则：审批流配置可版本化；实例保存当时流程快照。

### 2.12 import_jobs / import_errors

- import_jobs：导入任务。字段 file_name、entity_type、status pending/validated/confirmed/failed/cancelled、total_rows、valid_rows、error_rows、confirmed_at。
- import_errors：行级错误。字段 job_id、row_number、field、error_code、error_message、raw_data jsonb。
- 规则：上传后先校验，确认后才入业务表；临时数据 24 小时清理。

### 2.13 idempotency_records

- 字段：request_key varchar(100)、request_hash、response_status、response_body jsonb、processed_at。
- 唯一：`(tenant_id,request_key)`。用于 POST、成本归集、事件消费。

### 2.14 outbox_events / business_event_logs

- outbox_events：事件发件箱。字段 event_type、aggregate_type、aggregate_id、payload jsonb、status pending/published/dead、retry_count、available_at。
- business_event_logs：已处理业务事件日志。字段 event_id、consumer、status、error_message、processed_at。
- 唯一：`(event_id,consumer)` 保证消费幂等。

### 2.15 period_closes

- 职责：项目会计期间关账。
- 字段：project_id、period char(7)、status open/closing/closed/reopened、closed_by、closed_at、reopen_reason。
- 唯一：`(tenant_id,project_id,period)`。

## 3. progress 进度域

### 3.1 wbs

- 职责：WBS 层级和工作包，进度域权威实体。
- 字段：project_id；parent_id uuid NULL；code varchar(100)；name；node_type phase/work_package/task_container；owner_id；planned_start/end；actual_start/end；progress_pct numeric(9,6)；status。
- 外键：project_id、parent_id、owner_id。唯一 `(tenant_id,project_id,code)`；索引 parent_id。
- 层级：使用邻接表 + 物化路径 `path ltree [待确认扩展]`。

### 3.2 tasks

- 职责：工序任务。字段 wbs_id、code、name、duration_days numeric(10,2)、planned_start、planned_end、actual_start/end、calendar_id、constraint_type、constraint_date、progress_pct、status。
- 唯一 `(tenant_id,project_id,code)`；索引 wbs_id、status、planned_start。

### 3.3 task_links

- 职责：工序逻辑关系。字段 predecessor_id、successor_id、link_type FS/SS/FF/SF、lag_days numeric(10,2) DEFAULT 0。
- 唯一 `(predecessor_id,successor_id,link_type)`。禁止自关联和循环，应用拓扑校验并加数据库约束辅助。

### 3.4 plan_baselines / baseline_items

- plan_baselines：基线版本。字段 project_id、version、name、status draft/frozen/superseded、frozen_by、frozen_at。唯一 `(project_id,version)`。
- baseline_items：任务快照。字段 baseline_id、task_id、wbs_id、plan_start、plan_end、duration、plan_qty、snapshot。
- 规则：冻结后不可更新；变更通过新版本或变更单关联。

### 3.5 weekly_commits

- 职责：Last Planner 周承诺。字段 project_id、week_start date、task_id、committer_id、status promised/done/blocked/cancelled、block_code、block_reason、committed_qty、completed_qty。
- 唯一 `(project_id,week_start,task_id,committer_id)`。
- 历史周计划不可静默覆盖；取消必须记录原因。

### 3.6 progress_reports

- 职责：期间进度采集。字段 project_id、period、wbs_id、task_id NULL、report_type percent/quantity、pct、qty、reported_by、reported_at、source manual/import。
- 唯一 `(project_id,period,wbs_id,COALESCE(task_id,'00000000-...'),source)` 需在实现时改用可空字段表达式索引。

### 3.7 resource_demands

- 职责：人/机/材资源需求版本。字段 project_id、baseline_id、task_id、wbs_id、resource_type labor/plant/material、resource_id、uom、demand_date、period_week、qty、source manual/template/norm、version_no、adjustment_reason。
- 索引 `(project_id,resource_type,demand_date)`、`(task_id,version_no)`。

### 3.8 crews / workforces

- crews：班组。字段 name、leader_id、trade_type、status。
- workforces：人力/工种台账或人员分配。字段 crew_id、trade、headcount、skill_level、entry_date、exit_date。
- 注：实名制人员 SiteWorker 归 logistics；此表表达计划资源，不替代实名。

## 4. cost 成本域

### 4.1 cost_categories

- 职责：人材机管测等成本科目树。字段 parent_id、code、name、category_type labor/material/plant/subcontract/management/provision；status。
- 唯一 `(tenant_id,code)`。

### 4.2 norm_items / norm_prices

- norm_items：定额子目。字段 code、name、uom、labor_content、material_content、plant_content jsonb、status。
- norm_prices：地区/期间价格。字段 norm_item_id、region_code、period、labor_price、material_price、plant_price、adjustment_factor、total_price。
- 唯一 `(norm_item_id,region_code,period)`。金额 numeric，禁止 float。

### 4.3 boq_items / boq_links

- boq_items：GB 50500 清单五栏表。字段 project_id、code、name、feature、uom、quantity numeric(18,4)、unit_price numeric(18,4)、amount、category_id。
- boq_links：清单与 WBS 挂接。字段 boq_item_id、wbs_id、allocation_pct。唯一 `(boq_item_id,wbs_id)`。
- 校验：同一清单项分摊比例合计为 1。

### 4.4 budgets

- 职责：WBS × 期间 × 科目的目标成本。
- 字段：project_id、wbs_id、category_id、period、amount、baseline_id、change_order_id NULL、version_no、status。
- 唯一 `(project_id,wbs_id,category_id,period,version_no)`。

### 4.5 actual_costs

- 职责：实际成本不可变事实表。
- 字段：project_id、period、wbs_id、task_id NULL、category_id、source_type labor/material/plant/subcontract/expense/adjustment、source_id、qty、unit_price、amount、currency、posting_type normal/reversal、reversal_of_id NULL、idempotency_key。
- 唯一 `(tenant_id,idempotency_key)`、`(source_type,source_id,posting_type)`。
- 规则：只追加；冲正用负数事实，不更新/删除原事实。

### 4.6 earned_values

- 职责：EVM 物化结果。字段 project_id、period、wbs_id、pv、ev、ac、sv、cv、spi、cpi、tcpi、calculation_version、calculated_at。
- 唯一 `(project_id,period,wbs_id,calculation_version)`。可重建，重建必须产生新版本。

### 4.7 cash_flow_plans / payment_records

- cash_flow_plans：收付款计划。字段 project_id、contract_type、contract_id、direction in/out、planned_date、period、amount、status。
- payment_records：实际收付款。字段 plan_id NULL、settlement_id NULL、payment_date、amount、bank_ref、status、reconciled_at。

### 4.8 change_orders

- 职责：变更签证。字段 project_id、doc_number、title、change_type owner/design/site/subcontract；cost_impact、schedule_impact_days、boq_snapshot、status draft/assessing/approved/rejected；approved_at。
- 唯一 `(tenant_id,doc_number)`。审批通过后触发预算和基线新版本。

### 4.9 sub_contracts

- 职责：分包合同台账。字段 contractor_supplier_id、contract_no、name、amount、retained_pct、measurement_rule image_progress/quantity/milestone `[待确认]`、status。

## 5. procurement 采购域

### 5.1 suppliers

- 职责：供应商主数据。字段 code、name、supplier_type material/subcontract/service、qualification jsonb、bank_info jsonb、rating、blacklisted boolean、status。
- 唯一 `(tenant_id,code)`。敏感银行信息仅授权角色可见。

### 5.2 purchase_reqs

- 职责：采购需求。字段 project_id、req_number、source auto/manual、demand_id NULL、wbs_id、required_date、status draft/submitted/approved/rejected/converted/closed。

### 5.3 purchase_req_lines

- 字段：req_id、material_id、qty、uom、estimated_price、required_date、wbs_id、remark。

### 5.4 inquiries / inquiry_quotes / award_records

- inquiries：询价单。字段 inquiry_number、supplier_ids jsonb、deadline、status draft/invited/quoting/closed/awarded/cancelled。
- inquiry_quotes：报价。字段 inquiry_id、supplier_id、quote_no、total_amount、tax_rate、valid_until、status。
- inquiry_quote_lines：报价行，字段 quote_id、material_id、qty、unit_price、tax_amount。
- award_records：定标记录。字段 inquiry_id、winning_supplier_id、technical_score、commercial_score、decision_reason、approver_id。

### 5.5 purchase_contracts

- 职责：采购合同台账。字段 contract_number、supplier_id、title、amount、tax_rate、retained_pct、start_date、end_date、status。

### 5.6 purchase_orders / po_lines

- purchase_orders：采购订单。字段 po_number、contract_id NULL、supplier_id、project_id、warehouse_id、total_amount、status draft/approved/sent/partially_received/received/closed/cancelled。
- po_lines：订单行。字段 po_id、material_id、wbs_id、qty_ordered、qty_received、uom、unit_price、tax_rate、amount。

### 5.7 goods_receipts / gr_lines

- goods_receipts：到货验收单。字段 receipt_number、po_id、booking_id NULL、warehouse_id、received_at、inspector_id、status。
- gr_lines：验收行。字段 receipt_id、po_line_id、qty_delivered、qty_accepted、qty_rejected、reject_reason、batch_no、expiry_date NULL。
- 规则：合格数量触发入库；不合格走退货或隔离。

### 5.8 settlements / payment_requests

- settlements：三单匹配/对账。字段 settlement_number、supplier_id、contract_id、po_id、receipt_ids jsonb、invoice_no、matched_amount、difference_amount、status。
- payment_requests：付款申请。字段 settlement_id、amount、planned_payment_date、approval_status、paid_status。

## 6. material 物料域

### 6.1 materials

- 职责：物料主数据。字段 code、name、spec、category、base_uom、budget_price、standard_loss_pct、tax_rate、status。
- 唯一 `(tenant_id,code)`。

### 6.2 material_uom_conversions

- 职责：单位换算。字段 material_id、from_uom、to_uom、factor numeric(18,8)。唯一 `(material_id,from_uom,to_uom)`。

### 6.3 warehouses

- 职责：公司仓/项目仓。字段 code、name、warehouse_type company/project、project_id NULL、manager_id、location、status。

### 6.4 stock_batches

- 职责：批次库存余额。字段 warehouse_id、material_id、batch_no、quantity_on_hand、quantity_reserved、quantity_frozen、unit_cost、receipt_line_id、status。
- 唯一 `(warehouse_id,material_id,batch_no)`。可用量=on_hand-reserved-frozen，不允许负数。

### 6.5 stock_moves

- 职责：不可变库存流水。字段 move_number、warehouse_id、material_id、batch_id、move_type in/out/adjust/transfer/return/waste；direction sign；quantity、unit_cost、wbs_id、task_id、source_type、source_id、posted_at。
- 唯一 `(tenant_id,move_number)`；来源单据幂等键 `(source_type,source_id,line_id,move_type)`。

### 6.6 material_issues / material_issue_lines

- material_issues：领料单。字段 issue_number、project_id、warehouse_id、wbs_id、task_id、applicant_id、approver_id、status draft/submitted/approved/issued/returned/cancelled。
- material_issue_lines：领料行。字段 issue_id、material_id、batch_id、qty_requested、qty_issued、uom、purpose。

### 6.7 waste_reports

- 职责：损耗分析。字段 project_id、period、wbs_id、material_id、theoretical_qty、actual_qty、loss_qty、loss_pct、threshold_pct、alert_status。

## 7. logistics 后勤域

### 7.1 plants

- 职责：机械主数据唯一权威。字段 code、name、model、ownership owned/leased、supplier_id NULL、hourly_rate、shift_rate、status available/in_use/maintenance/retired。
- 唯一 `(tenant_id,code)`。

### 7.2 plant_hours

- 职责：台班记录。字段 sheet_number、project_id、plant_id、wbs_id、task_id、work_date、hours、shifts、fuel_qty、unit_rate、amount、operator_id、status draft/posted/reversed。
- 规则：posted 后发布事件；更正用 reversal 单据。

### 7.3 delivery_bookings / yard_slots

- delivery_bookings：到货预约。字段 po_id、supplier_id、vehicle_no、driver_name、driver_phone、booking_start、booking_end、slot_id、status waiting/approved/released/unloaded/cancelled。
- yard_slots：卸货区/堆场。字段 code、name、capacity、status。

### 7.4 camps / camp_rooms / occupancies

- camps：营地。字段 name、location、manager_id、status。
- camp_rooms：房间。字段 camp_id、room_no、capacity、gender_restriction、status。
- occupancies：入住记录。字段 room_id、site_worker_id、check_in、check_out、utility_fee。

### 7.5 site_workers / site_worker_dailies

- site_workers：实名制人员。字段 real_name、id_type、id_no_encrypted、trade、certificate_expiry、health_check_expiry、entry_date、exit_date、status。
- site_worker_dailies：每日考勤。字段 worker_id、work_date、attendance in/out/absent/leave、crew_id、temperature、checked_at。
- 唯一 `(worker_id,work_date)`。

### 7.6 site_diaries

- 职责：施工日志。字段 project_id、diary_date、weather jsonb、worker_count、plant_summary jsonb、completion_summary、safety_event、diarist_id、status draft/submitted/confirmed。
- 唯一 `(project_id,diary_date)`。附件通过 attachments 关联。

## 8. 实体关系摘要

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

## 9. 待确认字段

1. 项目群是否需要跨项目资源和 CPM。
2. ltree 扩展是否在部署基线中启用。
3. 分包计量规则：形象进度、实物量或节点。
4. 电子发票是否需要独立发票实体和税局接口。
5. 多币种是否进入 P5，当前仅预留 currency 字段。
