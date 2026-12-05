# P0-A 测试证据

> 记录时间：2026-12-05  
> 测试均为真实执行结果，未使用 Mock 替代 PostgreSQL / Redis 连接。

## 1. 测试总览

| 测试套件 | 执行命令 | 通过 | 失败 | 跳过 | 结果 |
|---|---|---:|---:|---:|---|
| 后端 pytest | `python -m pytest`（apps/api） | 21 | 0 | 0 | PASS |
| Worker pytest | `python -m pytest`（apps/worker） | 3 | 0 | 0 | PASS |
| 前端 Vitest | `pnpm --filter web test` | 4 | 0 | 0 | PASS |
| 后端 Ruff | `ruff check app tests` | - | - | - | PASS |
| 后端 mypy | `mypy app` | 17 源文件 0 问题 | - | - | PASS |
| Worker Ruff | `ruff check app tests` | - | - | - | PASS |
| 前端 ESLint | `pnpm --filter web lint` | 0 警告 0 错误 | - | - | PASS |
| 前端类型检查 | `pnpm --filter web typecheck` | 0 错误 | - | - | PASS |
| 前端构建 | `pnpm --filter web build` | Next.js 14.2.33 成功 | - | - | PASS |
| Compose 校验 | `docker compose config --quiet` | 退出码 0 | - | - | PASS |

自动化测试用例合计：**28 个全部通过，0 失败，0 跳过**。

## 2. 后端 pytest 明细（21 项）

| 文件 | 覆盖内容 |
|---|---|
| `test_config.py`（4） | 环境变量加载、CORS 逗号拆分、非法 APP_ENV 拒绝、缺失必填字段报错 |
| `test_health.py`（4） | `/health` 存活、`/health/ready` 真实 PG+Redis、request_id 回写、404 统一错误结构 |
| `test_storage.py`（11） | 存取删、不存在报错、删除幂等、6 类路径穿越拒绝、非法文件名清洗、空键拒绝 |
| `test_infra_connections.py`（2） | 真实 PostgreSQL `SELECT version()` 断言 16、真实 Redis ping 与读写往返 |

关键证据：

```text
21 passed, 2 warnings in 0.22s
```

警告为第三方库 DeprecationWarning（FastAPI 内嵌 OpenTelemetry、Starlette TestClient），非本项目代码问题。

## 3. Worker pytest 明细（3 项）

| 用例 | 覆盖内容 |
|---|---|
| `test_infra_ping_function_directly` | 任务函数直调，验证回显与 job_id |
| `test_infra_failing_raises` | 失败任务稳定抛出 RuntimeError，可被日志识别 |
| `test_job_enqueued_and_consumed_by_worker` | 真实 Redis 入队，Worker 消费并返回结果 |

证据：

```text
3 passed in 0.60s
```

## 4. 前端 Vitest 明细（4 项）

| 文件 | 用例 |
|---|---|
| `home.test.tsx`（1） | 首页渲染系统名称、阶段 P0-A |
| `api-client.test.ts`（3） | 健康检查成功、后端统一错误结构解析、网络异常归一化 |

证据：

```text
Test Files  2 passed (2)
Tests       4 passed (4)
```

## 5. 真实服务集成验证（容器内）

### 5.1 服务状态

```text
construction-postgres   Up (healthy)   0.0.0.0:5442->5432
construction-redis      Up (healthy)   0.0.0.0:6390->6379
construction-api        Up             0.0.0.0:8010->8010
construction-web        Up             0.0.0.0:3010->3000
construction-worker     Up
```

### 5.2 API 健康检查（HTTP 实测）

```text
GET http://localhost:8010/api/v1/health
-> {"status":"ok","app":"Construction PM","env":"development","version":"0.1.0"}

GET http://localhost:8010/api/v1/health/ready
-> {"status":"ok","dependencies":{"postgresql":"ok","redis":"ok"}}

GET http://localhost:3010 -> HTTP 200
```

### 5.3 容器内 ARQ 任务端到端

向 Worker 监听队列 `arq:construction-pm` 投递 `infra_ping`：

```text
ENQUEUED: True
RESULT: {'status': 'done', 'echo': 'container-test', 'job_id': 'p0a-container-4'}
```

Worker 日志记录开始与完成；投递 `infra_failing` 后日志输出 `ERROR` 级别、`error_type=RuntimeError` 与完整堆栈，证明失败可观测、可追踪。

### 5.4 数据库版本与空表确认

```text
PostgreSQL 16.15 on x86_64
Redis server 7.4.11
\dt -> Did not find any relations.   # P0-A 未创建任何业务表
```

## 6. Alembic 框架验证

```text
alembic heads   -> 退出码 0（空版本树，无业务迁移）
alembic current -> 退出码 0，连接真实 PostgreSQL 成功
```

## 7. CI 本地等价检查

远程仓库未配置，GitHub Actions 未实际触发，状态记为 **UNKNOWN（未运行）**。
已在本地逐条执行工作流中的等价命令（Ruff、mypy、pytest、ESLint、tsc、Vitest、build、`docker compose config`），全部通过。
