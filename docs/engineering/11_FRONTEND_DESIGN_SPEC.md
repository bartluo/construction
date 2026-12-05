# 前端设计规范

## 1. 技术基线

PROPOSAL：Next.js 14、TypeScript、Tailwind CSS、shadcn/ui、ECharts 5、TanStack Query、pnpm。状态管理优先使用服务端查询缓存，复杂表单使用 React Hook Form + Zod。

## 2. 信息架构

| 区域 | 页面 |
|---|---|
| 驾驶舱 | `/`、`/projects/[id]` |
| 进度 | `/projects/[id]/schedule`、`/weekly-plan`、`/progress` |
| 成本 | `/budget`、`/boq`、`/cost`、`/changes` |
| 采购 | `/suppliers`、`/procurement/inquiries`、`/contracts`、`/orders`、`/receipts`、`/settlements` |
| 物料 | `/materials/stock`、`/issues`、`/waste` |
| 后勤 | `/logistics/plants`、`/deliveries`、`/camps`、`/workers`、`/diary` |
| 管理 | `/admin/users`、`/admin/roles`、`/admin/price-lib`、`/admin/import` |
| 报表 | `/reports` |

## 3. 全局交互

1. 主布局：左侧导航、顶部项目切换器、全局搜索、通知、用户菜单。
2. 面包屑与页面标题必须显示当前项目，避免跨项目误操作。
3. 表格统一封装：列设置、筛选、分页、空状态、加载骨架、错误重试、导出。
4. 表单统一封装：必填标识、字段错误、未保存提醒、提交中禁用、幂等提示。
5. 危险动作使用二次确认：删除、作废、反过账、关账、冲正。
6. 金额右对齐，显示千分位；编辑态使用 Decimal 字符串，不用 number 浮点。
7. 权限组件只控制按钮和菜单展示；后端仍为最终授权。

## 4. 状态反馈

- 加载：骨架屏优先，按钮显示 loading。
- 空状态：说明原因，并提供主行动作。
- 错误：错误信息贴近字段；全局错误显示可理解原因和请求 ID。
- 成功：轻提示 + 列表刷新；审批和过账显示单据号。
- 后台任务：导入、月结、CPM 重算显示任务状态和结果下载。

## 5. 关键页面要求

| 页面 | 要求 |
|---|---|
| 甘特图 | 基线/实际/周计划泳道，支持缩放；组件选型见 ADR-008 |
| 周计划 | 拖拽或批量承诺，受阻原因码必填，PPC 卡片实时刷新 |
| 清单五栏表 | 支持 Excel 导入、行级错误、综合单价和合计复核 |
| EVM | S 曲线、SPI/CPI、TCPI、预算/实际/挣值对比 |
| 库存 | 批次、可用/冻结/在途数量清晰区分，禁止负库存提示 |
| 驾驶舱 | 项目 KPI、风险预警、单据待办、期间状态 |

## 6. 响应式和移动端

MVP Web 优先；P4 前以 H5 响应式支持施工日志、周计划、收货三个场景。微信小程序/APP 为 P5 待确认，不在当前 MVP 承诺内。

## 7. 前端质量

- TypeScript strict 开启。
- 组件单测覆盖表格、表单、权限、金额输入。
- Playwright 覆盖登录、项目切换、越权访问、周计划、采购到入库主链路。
- 页面不得直接拼接权限判断字符串，统一使用权限 Hook。
