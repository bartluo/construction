# API 设计规范

## 1. 基础约定

- 风格：REST API，统一前缀 `/api/v1`。
- 资源使用复数名词和 kebab-case：`/purchase-orders`。
- 项目嵌套资源：`/api/v1/projects/{projectId}/wbs`。
- 公司级资源：`/api/v1/suppliers`、`/api/v1/admin/users`。
- JSON 使用 UTF-8；时间使用 ISO 8601 带时区；日期使用 `YYYY-MM-DD`。
- OpenAPI 由 FastAPI 自动生成，并作为 P0 验收产物。

## 2. 统一响应

单个资源：

```json
{"data":{"id":"uuid","name":"示例"},"request_id":"..."}
```

列表：

```json
{"data":[],"page":{"next_cursor":"...","limit":50,"has_more":false},"request_id":"..."}
```

错误：

```json
{"error":{"code":"PERMISSION_DENIED","message":"无项目访问权限","details":[]},"request_id":"..."}
```

## 3. 分页、筛选、排序

- 高频流水和大表默认 cursor pagination：`?cursor=&limit=50`。
- 后台报表、需要跳页的表格可使用 offset pagination：`?page=1&page_size=50`，必须在服务文档标明。
- 筛选使用明确字段：`?status=approved&period=2026-12`。
- 排序：`?sort=-created_at,code`，前缀 `-` 表示降序；白名单字段排序。
- 最大 limit 默认 100，禁止一次拉全量。

## 4. 写入和幂等

- 创建使用 POST，完整更新使用 PUT，局部更新使用 PATCH。
- 状态流转使用专用动作：`POST /purchase-orders/{id}/approve`，不用 PATCH 随意改 status。
- 关键 POST 支持 `Idempotency-Key` 请求头，服务保存 request_key 和响应。
- 批量导入采用两步：上传校验返回 job_id，再确认提交。
- 删除只允许草稿；事实数据使用作废、冲正或反过账。

## 5. 金额和 Decimal

JSON 中金额以字符串传输，避免 JavaScript number 精度丢失，例如 `"1234.56"`。Pydantic 使用 Decimal 校验，前端使用 decimal 库或分为单位的整数工具处理。接口文档必须标注精度和单位。

## 6. 鉴权

每个接口声明：

1. 认证要求。
2. 权限点，例如 `material:stock_move:create`。
3. 数据范围：tenant/project/warehouse/supplier。
4. 是否项目成员或外部供应商。
5. 审计级别。

后端服务必须重复校验，不能只依赖前端路由或按钮隐藏。

## 7. 典型端点

| 模块 | 端点 |
|---|---|
| core | `/auth/login`、`/auth/refresh`、`/projects`、`/projects/{id}/members`、`/audit-logs` |
| progress | `/projects/{id}/wbs`、`/tasks/{id}/schedule`、`/baselines`、`/weekly-commits`、`/resource-demands` |
| cost | `/cost-categories`、`/boq-items`、`/budgets`、`/actual-costs`、`/earned-values`、`/periods/{period}/close` |
| procurement | `/suppliers`、`/purchase-requisitions`、`/inquiries`、`/purchase-orders`、`/goods-receipts`、`/settlements` |
| material | `/materials`、`/warehouses`、`/stock-batches`、`/stock-moves`、`/material-issues` |
| logistics | `/plants`、`/plant-hours`、`/delivery-bookings`、`/site-workers`、`/site-diaries` |

## 8. 错误码

| HTTP | code | 场景 |
|---|---|---|
| 400 | VALIDATION_ERROR | 请求字段不合法 |
| 401 | UNAUTHENTICATED | 未登录或 Token 失效 |
| 403 | PERMISSION_DENIED | 权限或数据范围不足 |
| 404 | NOT_FOUND | 资源不存在或不可见 |
| 409 | CONFLICT | 状态冲突、版本冲突、重复提交 |
| 422 | BUSINESS_RULE_VIOLATED | 库存不足、循环依赖、关账期间限制 |
| 429 | RATE_LIMITED | 触发限流 |
| 500 | INTERNAL_ERROR | 未预期异常 |

## 9. 审计

关键写接口必须记录操作者、实体、前后值、请求 ID、IP、User-Agent。外部供应商访问额外记录 supplier_id 和 Magic Link 会话 ID。
