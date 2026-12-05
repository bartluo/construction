# 业务领域边界和依赖关系

## 1. 权威数据归属

| 数据概念 | 权威模块 | 其他模块使用方式 | 禁止行为 |
|---|---|---|---|
| 公司、用户、角色、项目、成员 | core | 调用身份和项目服务获取快照 | 私自建用户或项目表 |
| WBS、工序、任务关系、基线 | progress | 通过服务读取 ID、编码、状态 | 其他模块修改排程字段 |
| 预算、成本科目、清单、实际成本、EVM | cost | 只读预算控制结果和成本余额 | 采购/物料直接写 ActualCost |
| 供应商、采购合同、订单、收货、结算 | procurement | 事件或服务查询履约状态 | 物料复制供应商主数据 |
| 物料、仓库、批次、库存流水 | material | 采购调用入库服务，成本订阅出库事件 | 采购直接改库存数量 |
| 机械主数据、台班、预约、营地、现场人员 | logistics | 进度引用机械资源，成本订阅台班事件 | progress/cost 另建机械主数据 |

## 2. 模块接口契约

### 2.1 core

- `get_tenant_context()`：解析租户、用户、数据范围。
- `require_project_member(project_id, permission)`：项目级授权。
- `next_document_number(tenant_id, doc_type, period)`：单据编号。
- `publish_audit_log()`：审计记录。
- `is_period_open(project_id, period)`：期间状态校验。

### 2.2 progress

- `get_wbs_snapshot(project_id, baseline_id)`。
- `schedule_cpm(project_id, task_set_id)`。
- `freeze_baseline(project_id, version)`。
- `publish_resource_demand(demand_version_id)`。

### 2.3 cost

- `post_actual_cost(command)`：只接受标准化成本命令。
- `reverse_actual_cost(source_doc, reason)`。
- `recompute_evm(project_id, period)`。
- `check_budget(wbs_id, category, amount)`。

### 2.4 procurement

- `create_purchase_requirement(demand_ref)`。
- `approve_purchase_order(po_id)`。
- `receive_goods(receipt_id)`。
- `match_settlement(settlement_id)`。

### 2.5 material

- `reserve_stock(project_id, material_id, qty)`。
- `receive_batch(warehouse_id, receipt_line_id)`。
- `issue_material(issue_id)`。
- `get_available_qty(material_id, warehouse_id)`。

### 2.6 logistics

- `get_plant(plant_id)`。
- `post_plant_hour(sheet_id)`。
- `create_delivery_booking(po_id)`。
- `post_site_diary(diary_id)`。

## 3. 跨域规则

1. WBS 是进度域权威数据；成本、采购、物料只能保存 `wbs_id` 外键和必要快照，不维护 WBS 层级。
2. Plant 主数据唯一归属 logistics；progress 的 ResourceDemand 只引用 `plant_id`，cost 只订阅台班成本事件。
3. 采购订单不直接改库存；验收合格后调用 material 的入库服务，由 StockMove 和 StockBatch 形成库存事实。
4. 领料单属于 material，材料成本事实属于 cost；`stock_move.posted` 事件触发成本归集。
5. 台班单属于 logistics，机械成本事实属于 cost；`plant_hour.posted` 事件触发成本归集。
6. 资源需求来自 progress，采购可人工调整采购需求，但必须保留来源版本和调整原因。
7. 变更签证由 cost 牵头评估成本，progress 评估工期；审批通过后分别生成预算版本和基线版本。
8. 所有模块共享 core 的租户 ID、项目 ID、用户 ID、权限和审计机制。

## 4. 禁止循环依赖示例

| 场景 | 错误做法 | 正确做法 |
|---|---|---|
| 领料后计成本 | material 直接插入 ActualCost | material 发布事件，cost 生成成本事实 |
| 采购收货入库 | procurement 更新 StockBatch | procurement 调用 material 入库服务 |
| 机械被任务使用 | progress 自建机械表 | progress 引用 logistics 的 Plant |
| 成本超预算拦截采购 | cost 反向操作采购单 | procurement 提交前调用 cost 预算校验服务 |

## 5. 共享数据快照

跨模块单据可保存不可变名称快照，用于历史追溯，例如采购订单保存物料名称、供应商名称；但主数据更新仍以权威模块为准。快照字段必须命名为 `*_snapshot` 或放在 `snapshot JSONB` 中。
