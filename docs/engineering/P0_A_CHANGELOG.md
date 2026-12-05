# P0-A 变更日志

> 阶段：Stage 1 / P0-A  
> 基线提交：`4924714`（Stage 0 文档基线）

## 1. Git 提交记录

| 提交 | 类型 | 说明 |
|---|---|---|
| `4924714` | chore | initialize construction pm repository（Stage 0 已存在） |
| `a0181ca` | chore | setup pnpm monorepo and docker compose foundation |
| `18e5b10` | feat | scaffold fastapi application with health, storage and alembic |
| `1942c48` | feat | add arq worker foundation |
| `db4cac5` | feat | scaffold nextjs 14 application with tailwind and shadcn base |
| `c052fc8` | ci | add github actions workflows and harden container builds |
| 收尾提交 | docs | add p0-a reports and readme |

后续 CI、文档、回归修复将在 P0-A 收尾提交中追加。

## 2. 新增文件（按模块）

### 工程根

- `.gitignore`、`.gitattributes`
- `package.json`、`pnpm-workspace.yaml`、`pnpm-lock.yaml`
- `docker-compose.yml`、`.env.example`、`README.md`
- `.github/workflows/backend.yml`、`.github/workflows/frontend.yml`

### 后端 `apps/api`

- `pyproject.toml`、`requirements.txt`、`requirements-dev.txt`、`requirements-lock.txt`
- `Dockerfile`、`.dockerignore`
- `app/main.py`：应用工厂、生命周期、CORS、请求 ID 中间件
- `app/core/config.py`：统一环境变量配置
- `app/core/logging.py`：JSON 日志与敏感信息脱敏
- `app/core/exceptions.py`：统一异常与错误响应结构
- `app/core/request_context.py`、`app/core/state.py`
- `app/api/health.py`：`/health` 与 `/health/ready`
- `app/infrastructure/db.py`：SQLAlchemy 2 异步引擎与会话工厂
- `app/infrastructure/redis_client.py`
- `app/infrastructure/storage/`：`StorageInterface` 抽象与 `LocalStorageAdapter`
- `app/modules/`：业务模块空占位（P0-A 不实现）
- `alembic.ini`、`alembic/env.py`、`alembic/script.py.mako`、`alembic/versions/`
- `tests/`：4 个测试文件共 21 个用例

### Worker `apps/worker`

- `pyproject.toml`、`requirements.txt`、`requirements-dev.txt`、`Dockerfile`、`.dockerignore`
- `app/settings.py`、`app/logging_config.py`、`app/tasks.py`、`app/main.py`
- `tests/test_worker.py`：3 个用例

### 前端 `apps/web`

- `package.json`、`next.config.mjs`、`tsconfig.json`、`tailwind.config.ts`、`postcss.config.mjs`
- `components.json`、`.eslintrc.json`、`vitest.config.ts`、`Dockerfile`、`.dockerignore`
- `src/app/`：layout、page、globals.css、loading、error、not-found
- `src/components/ui/`：button、card（shadcn 风格）
- `src/components/app-nav.tsx`、`src/lib/utils.ts`、`src/lib/api-client.ts`
- `tests/`：2 个测试文件共 4 个用例

## 3. 修改文件

- 无既有业务代码。仅对本阶段新建文件在自测中迭代修复（循环导入、配置解析、路径穿越策略、Worker 关闭方式、容器 pnpm 版本等），最终版本以工作区为准。
- `storage/.gitkeep` 保留存储目录；`storage/data/` 被忽略，不提交运行数据。

## 4. 删除文件

- 开发过程中临时创建并移除的 `apps/web/.npmrc`（方案改为在 Dockerfile 固定 pnpm 版本与构建开关），未进入任何提交。

## 5. 明确未触碰的范围

- 未创建任何业务 ORM 模型、业务表、业务迁移。
- 未实现认证、JWT、RBAC、租户隔离、RLS。
- 未修改 Stage 0 任何规划文档。
- 未配置远程仓库、未推送、未改分支保护。
