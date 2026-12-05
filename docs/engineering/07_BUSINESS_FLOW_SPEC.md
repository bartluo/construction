# 核心业务流程规范

## 1. 项目到 EVM 主流程

1. core 创建公司、项目、项目群、成员和角色。
2. progress 建立 WBS，分解工序并维护 FS/SS/FF/SF 关系。
3. progress 执行 CPM，确认计划后冻结 PlanBaseline。
4. progress 按工序、资源模板或定额生成 ResourceDemand 版本。
5. procurement 依据资源需求和库存缺口生成 PurchaseReq。
6. procurement 发起询价、报价、定标、合同和采购订单。
7. logistics 处理到货预约，procurement 到货验收。
8. material 根据合格验收行入库，形成 StockBatch 和 StockMove。
9. material 按 WBS/任务领料，出库后发布 `stock_move.posted`。
10. logistics 记录机械台班并发布 `plant_hour.posted`。
11. cost 订阅事件生成 ActualCost，月末重算 EVM 和驾驶舱指标。

## 2. Last Planner 周计划

```mermaid
stateDiagram-v2
  [*] --> LookAhead
  LookAhead --> Promised: 周会选择任务并指定责任人
  Promised --> Done: 周内完成并填报
  Promised --> Blocked: 受阻并填写原因码
  Blocked --> Promised: 下周重新承诺
  Done --> [*]
```

- Look-ahead 池：未来 2-6 周可执行任务。
- 周承诺：以周开始日期、任务、承诺人唯一。
- PPC = 本周按时完成承诺数 / 本周有效承诺总数；取消且审批通过的任务不计入分母。
- 受阻必须选择原因码并写说明；原因码由 core 统一字典维护。
- 历史周计划不可静默修改；更正使用补充记录。

## 3. 采购到入库

### 3.1 缺口算法

`采购缺口 = 某期间资源需求量 - 当前可用库存 - 已冻结预留 - 已批准未收货在途量 + 安全库存`

- 可用库存：on_hand - reserved - frozen。
- 在途量：已审批 PO 的未收货数量。
- 安全库存：物料-仓库维度配置，未配置按 0。
- 自动需求可人工调整，但必须保留来源版本、调整量和原因。

### 3.2 状态机

采购需求：draft → submitted → approved → converted → closed；驳回为 rejected。  
订单：draft → approved → sent → partially_received → received → closed；异常进入 cancelled。  
收货：draft → inspecting → accepted / partially_accepted / rejected；合格行调用入库。

### 3.3 不合格与退货

- 不合格数量不得进入可用库存。
- 需要退货时创建退货出库流水，关联收货行和供应商。
- 可隔离物料进入冻结批次，复检合格后释放，不合格则退货或报废。

## 4. 库存事务

1. 入库：采购收货、盘盈、退库。
2. 出库：领料、盘亏、报损、退货。
3. 调整：只允许凭盘点或审批单生成调整流水。
4. 批次：按仓库、物料、批次唯一；出库默认 FEFO（先到期先出），可手工指定但需权限。
5. 负数策略：系统禁止库存可用量为负；不足时事务失败并提示缺口。
6. 并发：同一批次出库使用行锁或序列化事务，提交后才释放预留。

## 5. 成本月结

1. T+1 日检查期间是否仍开放、来源单据是否全部过账。
2. 对领料、台班、分包计量、费用报销、人工工时执行幂等归集。
3. 生成或冲正 ActualCost，禁止修改历史事实。
4. 汇总 WBS × 科目 × 期间成本。
5. 基于预算版本和进度物化 PV、EV、AC 及 SPI/CPI。
6. 输出预警：SPI<0.95 或 CPI<0.95。
7. 管理层审批后 PeriodClose 置为 closed。
8. 关账后补录必须走 reopen 或下期调整，不能改写已关账期间。

## 6. 变更签证

1. 现场或业务人员发起 ChangeOrder，说明变更原因和影响范围。
2. cost 评估清单、定额、预算和现金流影响。
3. progress 评估工序、逻辑关系、工期和关键路径影响。
4. 按金额/工期阈值进入审批。
5. 审批通过后生成预算新版本；影响计划时冻结新基线版本。
6 旧版本保留，驾驶舱可对比变更前后。

## 7. 审批与通知

- 审批实例保存流程快照，避免后续流程配置变化影响历史单据。
- 通知渠道 MVP 为站内通知和邮件；微信/钉钉属于 P5 待确认。
- 所有通知只提示事项，不携带敏感附件永久链接。
