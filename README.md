# Construction PM 工程建设项目管理系统

面向施工企业的多项目工程建设管理系统。当前状态：**P0-A 工程基础设施已完成并测试；P0-B 数据库/权限/安全设计已完成多轮修订，Design Gate 为 HOLD；业务程序尚未开始实现**。已完成的是“可运行的工程骨架 + 设计文档”，不是业务功能。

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

## 9. 当前阶段状态

### 9.1 已完成（工程基础设施，P0-A）

- Monorepo、FastAPI、Next.js、ARQ Worker、PostgreSQL 16、Redis 7、Docker Compose。
- `/health` 存活探测与 `/health/ready` 真实依赖探测。
- 统一错误结构、请求 ID、日志脱敏、本地附件存储抽象。
- 28 个自动化测试（后端 21、Worker 3、前端 4）。

### 9.2 已完成（设计，P0-B）

- 数据库设计（57 个实体小节、58 条复合外键、RLS/触发器/函数设计）。
- 数据字典、RBAC 矩阵（168 个原子权限点、13 类角色）、业务流程、成本规则、CPM、API/前端规范。
- R3~R16 共 14 轮设计评审修订，含第三项目越权、DEFINER 探测、ActualCost 四层闭合、上下文真实性等修复。
- 452 条设计测试计划（**全部 NOT TESTED，仅为计划**）。

### 9.3 尚未通过

- **Design Gate HOLD**：R16 已进入远程；负责人独立审议后作出 HOLD，R15 曾判不完整；当前未 PASS。
- 设计尚未在真实 PostgreSQL 执行：0 张业务表、0 个 ORM 模型、0 个 Alembic 迁移。
- 所有 RLS、复合外键、触发器、成本/库存规则均未真实验证。

### 9.4 尚未开始（业务程序）

- 认证/JWT/验证码、RBAC、多租户上下文。
- 项目管理、WBS/CPM/周计划。
- 成本归集、ActualCost、EVM、月结。
- 采购、物料、仓库、库存、调拨。
- 机械台班、营地、实名制、施工日志。
- 审计日志、Outbox、导入、通知、报表。
- 前端业务页面与生产部署。

### 9.5 下一阶段目标（未来计划，不是当前授权）

> **当前 B1/B2/B3 均未授权。** 负责人已作出 Design Gate **HOLD**；HOLD 不是有条件通过。未来只有重新审议并书面 **PASS**，才进入 G1 B1 实施授权审查；PASS 不自动产生实施授权。B1 必须有独立实施授权，B2/B3 必须分别另行授权。当前只允许审计、复核和文档修正。

在 Gate PASS 且签发独立 B1 实施授权后，进入 **P0-B 实施**：

1. 建立真实 PostgreSQL 安全基线（数据库角色、`pgcrypto`、上下文表/函数）。
2. 第一批 9 张身份与组织核心表 + RLS + Alembic 迁移。
3. 第二批 5 张审计/事件/编号/幂等表；第三批 3 张附件/导入表。
4. 至少 30 条真实 PG 隔离/越权/外键测试通过。
5. 再做认证、RBAC、项目/成员、审计、Outbox；P0 验收后才进入 P1。

> 设计完成不等于程序功能完成；452 条测试计划不等于测试通过；本地测试不等同于远程 CI 通过。详见 `docs/audit/20261207/`。
>
> 审计最终基线：本轮复核基线 `2d4d3f2`（2026-12-07）；R16 已入库，Design Gate 为 **HOLD**（未 PASS），真实 PG 仍 0 张业务表。

### 9.6 审计基线时点（CURRENT BASELINE UPDATE）

- 审计执行时：`10b0a83`（R16 尚未推送）。
- 审计报告提交时：`0d7ba5d`（父提交 `b998785`）。
- 发布后校准时：`82a4598`。
- 决策包提交时：`f22f832`（37 提交 / 133 文件）。
- FINAL-003 修复前远程 `main`：`f1d040d`（38 提交 / 134 文件 / 49 Markdown / 31 Python / 15 TS+TSX）。
- FINAL-003 完成后的复核基线：`15296e3`（39 提交 / 135 文件 / 50 Markdown / 31 Python / 15 TS+TSX）。
- FINAL-004 完成后的复核基线：`2d4d3f2`（40 提交 / 136 文件 / 51 Markdown / 31 Python / 15 TS+TSX）。
- 本次 HOLD 定向修订提交：见 `git log -1`（仅设计/审计文档，不改变 Gate 为 PASS）。
- 当前状态：真实 PG 0 张业务表；设计测试 452 条 0 执行；Design Gate **HOLD**（负责人已作出，未 PASS）。
- **B1/B2/B3 均未授权**；HOLD 不等于“有条件通过”，PASS 也不自动授权 B2/B3。
- PD-15：技术决定已作出（库存表项目级 RLS，2026-12-07），项目负责人签署待定；只影响 P3 库存/调拨，不阻塞 B1 第一批 9 表；库存相关代码与数据库对象实施前仍须完成独立设计及测试审查。
- GD-01~GD-07、SCOPE-OPEN-01~05、PD-15 技术决定已记录于 `docs/decision/20261207/CONSTRUCTION_G0_FORMAL_OWNER_DECISION_REVIEW_001.md`；项目负责人签署待定；GD-06 为 DEFER、GD-07 维持 HOLD；技术决定不等于实施授权。
- 远程 GitHub Actions：0 次运行，状态为 `UNVERIFIED / NOT RUN`，不得写成 CI PASS。
