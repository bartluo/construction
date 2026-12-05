# Construction PM 工程建设项目管理系统

面向施工企业的多项目工程建设管理系统。当前处于 **P0-A 工程基线阶段**：只搭建可运行的工程骨架与基础设施，尚未包含任何业务功能（登录、RBAC、WBS、成本等都在后续阶段）。

## 1. 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2、Alembic、Pydantic v2 |
| 前端 | Next.js 14.2、TypeScript、Tailwind CSS、shadcn/ui、ECharts（后续接入） |
| 数据 | PostgreSQL 16、Redis 7 |
| 任务 | ARQ（独立 Worker 进程） |
| 工程 | pnpm workspace、Docker Compose、pytest、Vitest、Ruff、mypy、ESLint |

## 2. 目录结构

```text
construction/
├── apps/
│   ├── api/        # FastAPI 后端（健康检查、配置、存储抽象、Alembic 框架）
│   ├── web/        # Next.js 14 前端
│   └── worker/     # ARQ 后台任务 Worker
├── packages/       # 前端共享包（预留，当前为空占位）
├── infra/          # 基础设施脚本与 Docker 配置（预留）
├── storage/        # 本地附件存储根目录（数据不提交 Git）
├── docs/engineering/  # 架构基线与阶段文档
├── .github/workflows/ # CI 流水线
├── docker-compose.yml
└── pnpm-workspace.yaml
```

## 3. 环境要求

- Python 3.12（本机已验证 3.12.7）
- Node.js 22 及以上、pnpm 11（本机已验证 Node 24 / pnpm 11.25）
- Docker 与 Docker Compose

## 4. 环境变量

复制示例文件后按需修改：

```powershell
Copy-Item .env.example .env
```

关键变量说明：

| 变量 | 作用 |
|---|---|
| `DATABASE_URL` | 后端异步数据库连接串（asyncpg） |
| `DATABASE_URL_SYNC` | Alembic 迁移用同步连接串（psycopg） |
| `REDIS_URL` | Redis 连接，API 与 ARQ 共用 |
| `STORAGE_BACKEND` / `STORAGE_ROOT` | 附件存储后端与本地根目录 |
| `CORS_ALLOWED_ORIGINS` | 允许访问 API 的前端来源，逗号分隔 |
| `NEXT_PUBLIC_API_BASE_URL` | 浏览器访问 API 的地址 |

`.env` 已被 `.gitignore` 忽略，不会提交。示例中的密码仅用于本地开发，生产环境必须更换。

## 5. 一键启动（Docker Compose，推荐）

```powershell
docker compose up -d --build
docker compose ps
```

服务与端口（已避开本机常见占用）：

| 服务 | 地址 | 说明 |
|---|---|---|
| API | http://localhost:8010/api/v1/health | 存活探针 |
| API 就绪 | http://localhost:8010/api/v1/health/ready | 真实检查 PG 与 Redis |
| Web | http://localhost:3010 | Next.js 首页 |
| PostgreSQL | localhost:5442 | 仅本机访问 |
| Redis | localhost:6390 | 仅本机访问 |

停止服务：`docker compose down`；连数据卷一起清理：`docker compose down -v`（会删除本地数据库数据）。

## 6. 本地开发（不用 Docker 跑应用）

先启动数据库与缓存：

```powershell
docker compose up -d postgres redis
```

### 后端

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8010
```

### Worker

```powershell
cd apps/worker
# 可复用 api 的虚拟环境（已含 arq/pytest）
..\api\.venv\Scripts\python.exe -m arq app.main.WorkerSettings
```

### 前端

```powershell
pnpm install
pnpm --filter web dev
```

## 7. 运行测试与检查

```powershell
# 后端（需先启动 postgres 与 redis）
cd apps/api
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m mypy app
.\.venv\Scripts\python.exe -m pytest

# Worker
cd ..\worker
..\api\.venv\Scripts\python.exe -m ruff check app tests
..\api\.venv\Scripts\python.exe -m pytest

# 前端（仓库根目录）
pnpm --filter web lint
pnpm --filter web typecheck
pnpm --filter web test
pnpm --filter web build

# Alembic 框架自检（当前无业务迁移）
cd ..\api
$env:DATABASE_URL_SYNC='postgresql+psycopg://construction:construction_pwd@localhost:5442/construction_pm'
.\.venv\Scripts\python.exe -m alembic heads
```

## 8. 常见问题

1. **pip 安装失败、提示找不到包**：本机清华镜像偶发不可用，可临时指定官方源
   `pip install -i https://pypi.org/simple -r requirements-dev.txt`。
2. **端口被占用**：修改 `.env` 与 `docker-compose.yml` 中的端口映射（默认 5442/6390/8010/3010）。
3. **前端容器 pnpm 报 esbuild 构建脚本错误**：已在 Web Dockerfile 固定 pnpm 11.25 并放开构建脚本，请勿改回 corepack 默认最新版。
4. **健康检查返回 503**：表示 PostgreSQL 或 Redis 未就绪，先 `docker compose ps` 看依赖健康状态。
5. **控制台中文乱码**：执行 `$env:PYTHONIOENCODING='utf-8'` 后再运行 Python 命令。

## 9. 当前阶段边界

P0-A 只提供工程基线：应用骨架、健康检查、真实 PG/Redis 连接、ARQ 验证任务、本地附件存储抽象、CI。
**没有**认证、RBAC、多租户、业务表或任何业务 API；这些属于 P0-B 及以后，需单独授权。
