# P0-API-IMPLEMENT-001 实施报告：后端 API 基础能力与前后端联调

- 任务编号：P0-API-IMPLEMENT-001（子任务 P0-API-01 ~ P0-API-05）
- 分支：`main`
- 基线提交：`cc33c011999aec07c958365a1e312105880cc4a6`
- 本次提交：
  - `b7d3cd2c8f1ce3c8696f2038ae591dd73817a9d2` — `feat(api): implement backend API foundation and frontend integration`
  - `f60558ccc4ec446248572e8af6c800b76247b898` — `fix(ci): create placeholder .env before docker compose validation`
- 报告日期：2026-12-13

> 说明：本报告只记录真实执行过的命令与真实输出。本地存在 3 项因本机 Docker 引擎不可用而失败的用例，已如实列在第 6 节；同样的用例在 GitHub Actions（带真实 PostgreSQL/Redis service）中全部通过，见第 9 节。

---

## 1. 修改文件清单

| 状态 | 文件 | 说明 |
| --- | --- | --- |
| A | `apps/api/app/core/responses.py` | 统一成功信封 `Envelope[T]` / `PageInfo` / `build_envelope()` |
| A | `apps/api/app/core/auth.py` | 认证、租户、项目范围、权限依赖接口与安全边界（仅接口，无真实实现） |
| M | `apps/api/app/core/config.py` | `ENABLE_TEST_AUTH` 开关、环境边界校验、`get_request_settings()` |
| M | `apps/api/app/core/exceptions.py` | 新增 `UnauthenticatedError`(401)/`ForbiddenError`(403)；500 处理器回填 `X-Request-ID` 并使用应用 logger |
| M | `apps/api/app/api/health.py` | `/health/live`、`/health`（deprecated 兼容）、`/health/ready`（真实探测依赖） |
| M | `apps/api/app/main.py` | 应用工厂、lifespan 资源释放、`app.state.settings`、CORS `expose_headers`、请求 ID 校验与访问日志 |
| A | `apps/api/tests/test_responses.py` | 成功/校验/业务/404/500 信封、500 不泄漏、请求 ID 生成与校验（8 用例） |
| A | `apps/api/tests/test_auth_deps.py` | 401/403/503 认证边界、测试身份开关、租户/项目/权限依赖（14 用例） |
| A | `apps/api/tests/test_config_boundaries.py` | 生产 CORS 非通配、生产禁用测试认证、必填配置校验（7 用例） |
| A | `apps/api/tests/test_cors.py` | CORS 预检、未知来源不放行、`X-Request-ID` 暴露（3 用例） |
| A | `apps/api/tests/test_openapi.py` | OpenAPI 含三条健康路径、`/health` 标记 deprecated、`/docs` 可用（2 用例） |
| M | `apps/api/tests/test_health.py` | 改为信封断言，新增 live/ready/request-id/404 用例（5 用例） |
| M | `apps/web/src/lib/api-client.ts` | 新增 `apiGetEnvelope()`、`ApiEnvelope<T>`、`ReadinessResponse`、503 默认错误码；健康检查改指 `/api/v1/health/live` |
| M | `apps/web/tests/api-client.test.ts` | 成功用例适配信封结构 |
| M | `apps/web/tests/dashboard.test.tsx` | fetch mock 适配信封结构 |
| A | `apps/web/tests/lib/api-client-envelope.test.ts` | 信封解包、就绪检查 503 如实抛错、请求 ID 贯穿、网络不可达（8 用例） |
| M | `.env.example` | 生产 CORS 禁通配说明、`ENABLE_TEST_AUTH=false` |
| M | `.github/workflows/backend.yml` | `compose-validate` 步骤先用 `.env.example` 生成占位 `.env`（修复原本必失败的校验） |

无新增数据库表、ORM 模型、迁移文件、DDL/DML 脚本。

---

## 2. 模块说明

### 2.1 统一响应与异常处理（P0-API-01）

- `apps/api/app/core/responses.py`
  - `Envelope[T]`：`data` + `request_id`（列表响应额外带 `page`），泛型实现使用 PEP 695 语法。
  - `PageInfo`：`next_cursor` / `limit`（1~100，默认 50）/ `has_more`。
  - `build_envelope(data, *, page=None)`：从上下文变量取当前 `request_id`，保证响应体与日志、响应头三处一致。
- `apps/api/app/core/exceptions.py`
  - `AppException` 基类体系映射到契约错误码：`VALIDATION_ERROR`(400)、`UNAUTHENTICATED`(401)、`PERMISSION_DENIED`(403)、`NOT_FOUND`(404)、`CONFLICT`(409)、`BUSINESS_RULE_VIOLATED`(422)、`RATE_LIMITED`(429)、`INTERNAL_ERROR`(500)。
  - 500 由 Starlette 最外层 `ServerErrorMiddleware` 处理，绕过自定义中间件，因此处理器显式回填 `X-Request-ID` 响应头；响应体不含异常消息、堆栈、路径等敏感信息。
  - 校验错误（422 `RequestValidationError`）返回字段级 `details`，不泄漏内部类型对象。

### 2.2 应用基础设施（P0-API-02）

- `create_app(settings=None)`：可注入配置的工厂函数，路由统一挂载在 `/api/v1` 前缀下；OpenAPI 与 `/docs` 可用。
- lifespan：启动时按配置创建 engine / redis 客户端并放入 `app.state`，退出时 `finally` 中关闭并清空，避免连接泄漏。
- CORS：来源来自配置白名单，`expose_headers=["X-Request-ID"]`，不使用 `allow_origins=["*"]`。
- 请求 ID：仅接受 `^[A-Za-z0-9._-]{1,64}$`，非法或超长值一律重新生成 32 位 hex（防日志注入），并写回响应头与日志上下文。
- 访问日志：结构化记录 `method` / `path` / `status` / `duration_ms` / `request_id`。
- 配置边界（`config.py`）：
  - `production` 下 `CORS_ALLOWED_ORIGINS` 不可为空且不可含 `*`；
  - `ENABLE_TEST_AUTH` 仅在 `APP_ENV=test` 下允许为 `true`，否则启动即报错；
  - 必填项缺失（如 `REDIS_URL`）启动即失败，不带默认值兜底。

### 2.3 健康检查（P0-API-03）

- `GET /api/v1/health/live`：存活探针，只反映进程状态，不访问依赖。
- `GET /api/v1/health`：历史兼容别名，等价于 live，已在 OpenAPI 中标记 `deprecated`。
- `GET /api/v1/health/ready`：真实执行 `SELECT 1`（PostgreSQL）与 `PING`（Redis），任一失败返回 **503** 且 `status=degraded`，依赖明细逐个标注 `ok` / `unavailable`。**不伪造数据库连接成功状态**。

### 2.4 认证 / 租户 / 项目范围 / 权限依赖（P0-API-04）

`apps/api/app/core/auth.py` 只定义接口与安全边界，不含任何真实认证实现：

- 数据对象（frozen dataclass）：`AuthenticatedUser`、`TenantContext`、`ProjectScope`。
- 协议：`TokenVerifier`、`ProjectAccessResolver`、`PermissionResolver`。
- 依赖：`require_authenticated_user`、`require_tenant_context`、`require_project_scope`、`require_permission(code)`。
- 边界规则：
  - 缺失或非 `Bearer` 凭据 → 401；
  - 没有可用的 `TokenVerifier`（生产默认）→ 503 `AUTH_NOT_IMPLEMENTED`，绝不返回 200；
  - 测试身份（`TestOnlyIdentityVerifier`，token 形如 `test:<user_id>@<tenant_id>`）仅在 `APP_ENV=test` 且 `ENABLE_TEST_AUTH=true` 时注入，权限集恒为空，`is_test_identity=True`；
  - 无租户上下文 → 403；项目解析器不可用 → 503；权限解析器不可用 → 503，无权限 → 403。
- 不伪造 JWT、不提供任何绕过认证的生产接口、不把固定用户身份当作真实认证。

### 2.5 前端 API Client 联调（P0-API-05）

- `apiRequest` 保持"原样返回响应体"的行为，避免破坏已依赖信封的 `permissions/adapter.ts` 与 `auth/adapter.ts`；
- 新增 `apiGetEnvelope<T>()` 显式解包 `data`，缺失 `data` 抛 `ApiClientError(502, "INVALID_RESPONSE")`；
- `fetchHealth()` 指向 `/api/v1/health/live`；新增 `fetchReadiness()` 指向 `/api/v1/health/ready`，后端 503 时如实抛出错误（不降级为"正常"）；
- 请求默认携带 `X-Request-Id`，后端返回的 `request_id` 优先；
- 后端不可达时抛 502 `NETWORK_ERROR`，页面文案为"无法连接服务"。

---

## 3. 新增路由与请求/响应示例

本阶段**没有新增业务路由**，仅有健康检查路由（统一前缀 `/api/v1`）：

### 3.1 `GET /api/v1/health/live`

请求：

```http
GET /api/v1/health/live HTTP/1.1
Host: localhost:8010
X-Request-Id: client-trace-001
```

响应（200，真实 curl 输出）：

```json
{
  "data": {
    "status": "ok",
    "app": "Construction PM",
    "env": "development",
    "version": "0.1.0"
  },
  "request_id": "client-trace-001"
}
```

### 3.2 `GET /api/v1/health`（兼容别名，deprecated）

响应体与 `/health/live` 同构，OpenAPI 中标记 `deprecated: true`。

### 3.3 `GET /api/v1/health/ready`

依赖正常时（GitHub Actions 实测）：

```json
{
  "data": { "status": "ok", "dependencies": { "postgresql": "ok", "redis": "ok" } },
  "request_id": "…"
}
```

依赖不可用时（本地 Docker 停机时实测，HTTP 503）：

```json
{
  "data": { "status": "degraded", "dependencies": { "postgresql": "unavailable", "redis": "unavailable" } },
  "request_id": "…"
}
```

### 3.4 错误响应示例（404，统一错误信封）

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "请求的资源不存在",
    "details": null
  },
  "request_id": "client-trace-001"
}
```

### 3.5 认证边界示例（未配置真实校验器时）

```http
GET /api/v1/example HTTP/1.1
Authorization: Bearer any-token
```

```json
{
  "error": { "code": "AUTH_NOT_IMPLEMENTED", "message": "认证能力尚未实现", "details": null },
  "request_id": "…"
}
```

HTTP 状态码 503；无 `Authorization` 头时返回 401 `UNAUTHENTICATED`。

---

## 4. 联调结果

真实执行方式：本地启动 `uvicorn`（新代码）监听 8010，使用 `curl` 与真实前端 `api-client.ts`（Node 22 直接 import）访问。

| 验证项 | 结果 |
| --- | --- |
| `GET /api/v1/health/live` | 200，信封结构与 `data` 字段正确 |
| `GET /api/v1/health` | 200，与 live 同构 |
| `GET /api/v1/health/ready`（Docker 停机） | **503 `degraded`**，如实反映依赖不可用 |
| CORS 预检（`Origin: http://localhost:3010`） | `access-control-allow-origin: http://localhost:3010` |
| 未知来源预检 | 不返回放行头 |
| `X-Request-Id: client-trace-001` | 响应头与响应体 `request_id` 一致 |
| 404 未知路由 | 统一错误信封，`request_id` 透传 |
| 前端 `fetchHealth()` → 真实后端 | `{"status":"ok","app":"Construction PM","env":"development","version":"0.1.0"}` |
| 前端 `fetchReadiness()` → 真实后端（依赖不可用） | 抛出错误（本地因 PG 不可达耗时 8.2s，超过客户端 8s 超时 → 408 `TIMEOUT`），未伪造成功 |
| 前端 404 错误解析 | `404 NOT_FOUND`，`requestId` 与客户端发送的 UUID 一致（端到端 ID 贯穿） |

---

## 5. 实际测试命令与结果

### 5.1 后端（`apps/api`，Python 3.12）

```powershell
.venv\Scripts\python.exe -m ruff check app tests
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -q
```

真实输出：

- ruff：`All checks passed!`
- mypy：`Success: no issues found in 19 source files`
- pytest：`57 tests collected, 54 passed, 3 failed`（失败项见第 6 节，均为本机 Docker 不可用导致）

### 5.2 前端（`apps/web`，Node 22.23.4 / pnpm 11.25.0）

```powershell
npx --yes pnpm@11.25.0 install --frozen-lockfile
npx --yes pnpm@11.25.0 lint
npx --yes pnpm@11.25.0 typecheck
npx --yes pnpm@11.25.0 test
npx --yes pnpm@11.25.0 build
```

真实结果：

- ESLint：`✔ No ESLint warnings or errors`
- tsc：通过（无类型错误）
- Vitest：`44 passed`
- `next build`：成功，13 条路由静态生成完成

---

## 6. 失败项及原因

本地 pytest 3 项失败，**全部源于本机环境，不是代码缺陷**：

| 用例 | 本地失败原因 | 根因 |
| --- | --- | --- |
| `tests/test_health.py::test_readiness_checks_real_dependencies` | 断言 200，实得 503 | PostgreSQL/Redis 不可达 |
| `tests/test_infra_connections.py::test_real_postgresql_select_one` | `ConnectionRefusedError` (WinError 1225) | 本机无 PostgreSQL 服务 |
| `tests/test_infra_connections.py::test_real_redis_ping_and_roundtrip` | redis `ConnectionError` (6390) | 本机无 Redis 服务 |

本机阻塞详情：Docker Desktop 引擎不可用（`dockerDesktopLinuxEngine` 管道不存在；`com.docker.service` 已停止且 `net start` 返回 System error 5；WSL `Ubuntu-22.04` 启动报 `HCS/ERROR_FILE_NOT_FOUND`，docker-desktop 每约 2 分钟重启失败），本机亦无独立 PostgreSQL/Redis 服务或二进制。已尝试启动 Docker Desktop、`wsl --shutdown` 后重启、`Start-Service`/`net start`，均未恢复。

处理方式：**未跳过、未放宽断言**。上述用例在 GitHub Actions 中由真实 PostgreSQL 16 / Redis 7 service 支撑并通过（第 9 节 `api-test` 输出 `57 passed`）。

另：首次 CI（`b7d3cd2`）`compose-validate` 失败，原因是 `docker-compose.yml` 通过 `env_file: .env` 引用不入库的 `.env`，`docker compose config --quiet` 直接报 `env file ... not found`。该问题在基线即存在，与本阶段代码无关。修复方式为在 CI 中用 `.env.example` 生成占位 `.env`（不含任何真实密钥），本地已用同样方式验证 `docker compose config --quiet` 退出码 0，修复后 CI 全绿。

---

## 7. 未实现 / 未验证的安全能力清单

明确标注，避免误读：

1. **真实认证未实现**：没有 JWT 签发/校验、密码校验、会话管理；生产环境调用受保护依赖一律返回 503 `AUTH_NOT_IMPLEMENTED`。
2. **权限数据未接入**：`PermissionResolver` 无真实实现；测试实现恒返回无权限。
3. **项目范围解析未实现**：无租户/项目数据库查询，`TestOnlyProjectAccessResolver` 仅回显入参。
4. **多租户隔离未在数据库层验证**：本阶段未建表、未写 RLS，租户隔离仅停留在接口契约层。
5. **限流未实现**：仅保留 `RATE_LIMITED` 错误码定义。
6. **测试身份不是生产认证**：`TestOnlyIdentityVerifier` 只在 `APP_ENV=test` + `ENABLE_TEST_AUTH=true` 生效，权限恒空，生产配置下启用会直接启动失败。
7. **`source="system"` 未被当作可信系统身份**：本阶段未引入任何可信系统身份机制。
8. **前端会话存储未实现**：登录接口即使响应，前端也不会建立登录状态（`auth/adapter.ts` 明确抛出能力缺口）。

---

## 8. 数据库零越权声明

- 未创建任何业务表、ORM 模型或 Alembic 迁移（`alembic heads` 无新增版本）。
- 未执行任何 DDL/DML，未修改 RLS 策略、数据库角色或权限。
- 未构造任何真实业务数据。
- 未修改 GD-06 / GD-07 / G0 / B1 / B2 / B3 任何状态。
- 健康检查的 PostgreSQL 探测仅执行只读 `SELECT 1`，Redis 仅执行 `PING`。
- 本报告中的静态检查（ruff/mypy/ESLint/tsc）不代表数据库安全验证。

---

## 9. CI 结果（GitHub Actions，仓库 `bartluo/construction`）

### 9.1 backend-ci

- 首次运行：Run ID `49124534965`（SHA `b7d3cd2`）→ **failure**
  - `api-test` ✓、`worker-test` ✓、`compose-validate` ✗（`.env` 缺失）
- 修复后运行：Run ID `49125012189`（SHA `f60558c`）→ **success**
  - `api-test` ✓（1m0s 内完成，`ruff check` → `All checks passed!`；`mypy app` → `Success: no issues found in 19 source files`；`pytest -v` → **57 passed**，真实 PostgreSQL 16 与 Redis 7 service）
  - `worker-test` ✓
  - `compose-validate` ✓

### 9.2 frontend-ci

- Run ID `49124534948`（SHA `b7d3cd2`）→ **success**（install / lint / typecheck / test / build 全通过）

### 9.3 提交 SHA

- 功能提交：`b7d3cd2c8f1ce3c8696f2038ae591dd73817a9d2`
- CI 修复提交：`f60558ccc4ec446248572e8af6c800b76247b898`
- 报告提交：`docs(reports): add P0-API implementation report`（紧随 `f60558c`，即当前 `main` HEAD）

---

## 10. 结论

- P0-API-01 ~ P0-API-05 的代码实现与测试已完成并通过 CI（后端 57 passed，前端 44 passed，构建成功）。
- 本地 3 项失败仅由本机 Docker 不可用导致，已在 CI 中由真实依赖验证通过，未做任何跳过或放宽。
- 认证、租户、权限仅提供接口与安全边界，真实能力明确标记为未实现，不存在伪造认证或伪造数据库状态的情况。
- 未对数据库做任何结构性或数据性变更。
