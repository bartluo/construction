# P0-WEB 前端基础框架实施报告

- 任务编号：`P0-WEB-IMPLEMENT-001`
- 执行分支：`main`
- 基线：`9a7a0facc40284fbde93dbb75a9ee6365b070d55`（开始前已确认 `HEAD` = `origin/main`，工作区干净）
- 实施范围：仅 `apps/web`，未触及数据库、ORM、迁移、RLS、PostgreSQL 角色与任何授权状态

## 1. 新增的前端能力

- 应用布局：顶部导航、侧边栏、面包屑、`PageHeader`、内容容器、窄屏抽屉式导航。
- 路由框架：`/login`、`/dashboard`、`/projects`、`/organization/users`、`/organization/roles`、`/organization/members`、`/progress`、`/cost`、`/procurement`、`/materials`、`/logistics`；`/` 重定向到 `/dashboard`。业务页面只提供可运行框架，未接入业务接口，不展示虚构数据。
- 权限基础设施：`PermissionCode`（按 06 权限矩阵生成的全量权限码联合类型）、`PermissionAdapter`（统一调用 `GET /api/v1/me/permissions`）、`PermissionProvider`、`usePermission()`、路由守卫 `PermissionGate`、菜单显示控制、按钮级 `Can` 组件。无 Provider、加载中、未授予、权限服务不可用、未登录等情形一律默认拒绝。
- 数据层：TanStack Query（`QueryClient` 统一重试策略：401/403/404 不重试）、统一 API Client（支持 GET/POST/PUT/PATCH/DELETE、`X-Request-Id` 透传、401/403/404/500 统一错误描述）、Zod 表单校验基础设施 `useZodForm`。
- 通用组件：`DataTable`、`SearchBar`、`FilterPanel`、`FormField`、`ConfirmDialog`、`StatusBadge`、`EmptyState`、`LoadingState`、`ErrorState`、`PageHeader`，均具备实际可运行行为。
- 登录页：登录 UI 与前端状态结构，经认证适配层调用 `POST /api/v1/auth/login`；接口不可用或 404 时明确显示“认证服务暂不可用”，不伪造 JWT，不伪造登录成功。
- 菜单为开发期静态配置（`src/lib/navigation/menu.ts`），文件内明确声明其不代表服务端授权结果；可见性由权限上下文决定。

## 2. 主要文件变更

新增：

- `apps/web/src/app/(app)/layout.tsx` 及 `dashboard/projects/organization/*/progress/cost/procurement/materials/logistics` 页面
- `apps/web/src/app/login/page.tsx`
- `apps/web/src/components/layout/{app-shell,sidebar,topbar,breadcrumbs,module-placeholder}.tsx`
- `apps/web/src/components/providers/app-providers.tsx`
- `apps/web/src/components/dashboard/dashboard-overview.tsx`
- `apps/web/src/components/auth/login-form.tsx`
- `apps/web/src/components/ui/{data-table,search-bar,filter-panel,form-field,confirm-dialog,status-badge,empty-state,loading-state,error-state,page-header}.tsx`
- `apps/web/src/lib/permissions/{codes,adapter,permission-provider,can,route-guard}.tsx|ts`
- `apps/web/src/lib/auth/adapter.ts`
- `apps/web/src/lib/forms/use-zod-form.ts`
- `apps/web/src/lib/navigation/menu.ts`
- `apps/web/src/lib/query-client.ts`
- 测试：`tests/permissions/*`、`tests/components/common.test.tsx`、`tests/lib/*`、`tests/dashboard.test.tsx`

修改：

- `apps/web/src/lib/api-client.ts`：在保留 `apiGet`、`fetchHealth`、`ApiClientError` 的前提下扩展统一请求与错误描述，向后兼容。
- `apps/web/src/app/layout.tsx`：接入 `AppProviders`（TanStack Query）。
- `apps/web/src/app/page.tsx`：由静态首页改为重定向到 `/dashboard`。
- `apps/web/package.json`、`pnpm-lock.yaml`：新增 `@tanstack/react-query@5.62.11`、`zod@3.24.1`，其余为依赖排序变化。

删除：

- `apps/web/src/components/app-nav.tsx`（由 `AppShell` 取代）
- `apps/web/tests/home.test.tsx`（由 `tests/dashboard.test.tsx` 等取代）

## 3. 实际测试命令与结果

在 `d:\construction` 下执行（Node 22.23.4 / pnpm 11.25.0）：

| 命令 | 结果 |
|---|---|
| `pnpm --filter web typecheck`（`tsc --noEmit`，strict） | PASS |
| `pnpm --filter web test`（`vitest run`） | PASS：7 个测试文件 / 36 个用例全部通过 |
| `pnpm --filter web build`（`next build`） | PASS：编译成功，15 个静态页面生成 |

首次 `next build` 因历史 `.next/standalone` 残留目录报 `EPERM`，清理 `.next` 后重建通过；该目录为构建产物，不在版本控制内。

测试覆盖：

- 组件测试：DataTable（数据/空/加载/错误）、SearchBar、FilterPanel、ConfirmDialog（确认/取消/Esc）、StatusBadge、三种状态组件。
- 路由守卫：未加载权限默认拒绝、已授予放行、未授予拒绝、未登录提示、权限服务不可用提示。
- 权限上下文：无 Provider 默认拒绝、按钮级控制、菜单可见性、401/502 适配层状态。
- API 错误：401/403/404/500 描述映射、错误体解析、默认错误码、`X-Request-Id` 透传。
- 登录：认证服务不可达与 404 时的“服务暂不可用”展示、本地校验失败不发起请求。

## 4. 尚未接入的后端接口

- `GET /api/v1/me/permissions`：权限适配层已按统一响应结构预留，后端未实现，前端按默认拒绝处理。
- `POST /api/v1/auth/login`：认证适配层已预留，后端未实现；前端会话存储（Token 保存/刷新/登出）未实现，登录成功后也不会伪造登录状态。
- 各业务模块的列表/详情接口：本轮未接入，页面只提供框架。

## 5. 是否影响原有功能

- 未改变既有 API Client 的公开函数与错误结构，仅新增能力。
- `/` 由静态首页改为重定向 `/dashboard`；原首页内容（环境、阶段提示）由工作台承接。
- 未改动后端 `apps/api`、`apps/worker`、数据库与部署配置。

## 6. 提交 SHA

- 代码提交：`09be77c655f49f194e062c0d837e6b4f208974cb`
- 本报告随同一次独立文档提交推送至 `main`（见该提交记录）。

## 7. CI 运行结果

`NOT RUN`（本轮未触发 GitHub Actions）
