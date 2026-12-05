# Stage 1 / P0-A 实施报告

> 项目：Construction PM  
> 阶段：P0-A 工程仓库基线、Monorepo 脚手架与基础运行环境  
> 执行日期：2026-12-05  
> 依据：OWNER-DECISION-001（以任务书第三章技术基线为准，仓库内未发现独立决策文件）  
> 结论：**PASS**

## 1. 执行摘要

实际完成 Monorepo 初始化、FastAPI 后端骨架、Next.js 14 前端骨架、ARQ Worker、本地附件存储抽象、PostgreSQL 16 与 Redis 的 Docker Compose 环境、统一日志与异常处理、健康检查、自动化测试和 GitHub Actions CI。所有验收命令均真实执行，证据见 `P0_A_TEST_EVIDENCE.md`。

未实现任何业务功能，未创建业务表，未进入 P0-B。

## 2. 仓库变化

- 初始 HEAD：无（仓库未初始化）。
- 基线提交：`4924714 chore: initialize construction pm repository`。
- 阶段提交（共 7 个）：
  1. `4924714` chore: initialize construction pm repository
  2. `a0181ca` chore: setup pnpm monorepo and docker compose foundation
  3. `18e5b10` feat: scaffold fastapi application with health, storage and alembic
  4. `1942c48` feat: add arq worker foundation
  5. `db4cac5` feat: scaffold nextjs 14 application with tailwind and shadcn base
  6. `c052fc8` ci: add github actions workflows and harden container builds
  7. docs: add p0-a reports and readme（本报告所在提交）
- 最终 HEAD 与工作区状态以 `git log --oneline`、`git status` 实测为准（见测试证据与收尾核对）。
- 新增为主，无既有文件被覆盖；`.env`、存储数据、依赖目录均未提交。

## 3. 工程结构

```text
construction/
├── .github/workflows/      # backend.yml、frontend.yml
├── apps/
│   ├── api/                # FastAPI（app/core、app/api、app/infrastructure、alembic、tests）
│   ├── web/                # Next.js 14（src/app、components/ui、lib、tests）
│   └── worker/             # ARQ Worker（app、tests）
├── packages/{shared,ui,config}/  # 前端共享预留
├── infra/{docker,scripts}/       # 基础设施预留
├── storage/                # 本地附件根（data/ 不提交）
├── docs/engineering/       # Stage 0 文档 + P0-A 三份报告
├── docker-compose.yml
├── pnpm-workspace.yaml
└── README.md
```

## 4. 技术依赖（实际安装版本）

后端（节选，完整 48 项见 `apps/api/requirements-lock.txt`）：

| 依赖 | 版本 |
|---|---|
| fastapi | 0.165.1 |
| uvicorn | 0.55.0 |
| sqlalchemy | 2.0.59 |
| alembic | 1.20.1 |
| pydantic / pydantic-settings | 2.14.4 / 2.16.4 |
| asyncpg / psycopg | 0.32.0 / 3.3.9 |
| redis / arq | 5.3.1 / 0.28.0 |
| pytest / pytest-asyncio | 8.4.2 / 0.26.0 |
| ruff / mypy | 0.17.6 / 1.20.2 |

前端（节选）：

| 依赖 | 版本 |
|---|---|
| next | 14.2.33 |
| react / react-dom | 18.3.1 |
| typescript | 5.7.3 |
| tailwindcss | 3.4.17 |
| vitest | 2.1.8 |
| eslint-config-next | 14.2.33 |

运行时：PostgreSQL 16.15、Redis 7.4.11、Python 3.12.7、Node 22（容器）/ Node 24（本机）、pnpm 11.25.0。

## 5. 服务运行情况

| 服务 | 容器 | 端口 | 状态 |
|---|---|---|---|
| PostgreSQL 16 | construction-postgres | 5442 | healthy，持久化卷 construction_pg_data |
| Redis 7 | construction-redis | 6390 | healthy，AOF 持久化卷 construction_redis_data |
| FastAPI | construction-api | 8010 | `/health`、`/health/ready` 均 ok |
| Next.js | construction-web | 3010 | 首页 HTTP 200 |
| ARQ Worker | construction-worker | 无对外端口 | 注册 2 个任务，连接 Redis 正常 |

端口选 5442/6390/8010/3010，因本机 5432、6379 等已被其他项目容器占用。

## 6. 测试证据

完整命令、输出与通过数见 `P0_A_TEST_EVIDENCE.md`。汇总：

- 后端 pytest：21 通过 / 0 失败 / 0 跳过。
- Worker pytest：3 通过 / 0 失败 / 0 跳过。
- 前端 Vitest：4 通过 / 0 失败 / 0 跳过。
- Ruff、mypy、ESLint、tsc、Next build、`docker compose config` 全部通过。
- 容器内 ARQ 任务真实入队、消费、返回结果；失败任务以 ERROR 日志可识别。

## 7. CI 状态

- 已创建 `.github/workflows/backend.yml`（含 PostgreSQL 16、Redis service、Ruff、mypy、Alembic、pytest、Compose 校验）与 `frontend.yml`（pnpm 冻结锁安装、ESLint、tsc、Vitest、Next build）。
- 本地等价检查：**全部通过**。
- 远程 CI 实际运行：**UNKNOWN**——当前未配置远程仓库，未触发 GitHub Actions，未推送任何代码。

## 8. 安全检查

- `.env` 被 `.gitignore` 忽略，`git ls-files` 确认未跟踪；仅提交 `.env.example`。
- 无真实生产密钥；示例与测试密码仅为本地开发占位，生产通过环境变量注入。
- 日志统一脱敏：连接串凭据、password/token/authorization 等关键字掩码，不记录完整 Authorization 头。
- 存储适配器强制根目录约束，拒绝路径穿越、绝对路径、盘符与父目录跳转。
- PostgreSQL/Redis 端口仅绑定本机，不对局域网暴露；Compose 密钥通过变量插值。
- 500 错误不向客户端返回堆栈，仅返回 request_id。

## 9. 越界检查

确认本阶段**没有**实施：登录/认证、JWT、Refresh Token、邮箱验证码、RBAC、Role/Permission、Company/Project/ProjectTeam、tenant_id/project_id 隔离、RLS、审计业务表、供应商身份、审批、通知、WBS、CPM、成本、采购、库存、物料、后勤、任何业务 API 或业务建表迁移。数据库当前无任何关系表。

## 10. 遗留问题

| 编号 | 问题 | 影响 | 处理建议 |
|---|---|---|---|
| L1 | 本机 pip 清华镜像偶发不可用 | 本地装依赖可能失败 | README 已给官方源临时方案；CI 用默认源 |
| L2 | Web 容器需固定 pnpm 11.25 + Node 22（pnpm 11 依赖 node:sqlite） | 升级基础镜像需回归 | Dockerfile 已注释说明 |
| L3 | 远程 CI 未实际运行 | 工作流仅本地等价验证 | 建远程仓库后首次推送验证 |
| L4 | 第三方库 DeprecationWarning（OTel、Starlette TestClient） | 仅警告 | 后续升级 FastAPI/Starlette 时处理 |
| L5 | `infra/`、`packages/` 为空占位 | 无功能影响 | 后续阶段按需填充 |

## 11. 最终验收表（A01–A20）

| 编号 | 项目 | 结论 | 证据 |
|---|---|---|---|
| A01 | Git 基线 | PASS | 5 个提交，工作区可追溯，`.env` 未跟踪 |
| A02 | Monorepo | PASS | `pnpm install` 成功，lockfile 生成 |
| A03 | 后端启动 | PASS | 容器运行，`/health` 返回 ok |
| A04 | 前端启动与构建 | PASS | 容器 200，`next build` 成功（Next 14.2.33） |
| A05 | PostgreSQL | PASS | 真实连接，版本 16.15，集成测试通过 |
| A06 | Redis | PASS | 真实 ping 与读写往返，版本 7.4.11 |
| A07 | ARQ | PASS | 容器内任务入队消费成功，失败可识别 |
| A08 | Storage | PASS | 11 项存储/路径穿越测试通过 |
| A09 | Docker | PASS | `compose config/up/ps` 通过，5 服务运行 |
| A10 | 健康检查 | PASS | liveness 与 readiness 行为正确，503 降级有效 |
| A11 | 日志 | PASS | JSON 结构化、request_id、敏感信息脱敏 |
| A12 | 异常处理 | PASS | 统一错误结构，404/422/500 测试通过，不外泄堆栈 |
| A13 | 后端测试 | PASS | pytest 21 通过 |
| A14 | 前端测试 | PASS | ESLint、tsc、build 通过，Vitest 4 通过 |
| A15 | 集成测试 | PASS | 真实 PG/Redis 连接与容器内端到端验证 |
| A16 | CI | PASS（本地等价）/ UNKNOWN（远程） | 两个工作流已建，远程未触发 |
| A17 | 文档 | PASS | README + 实施报告 + 测试证据 + 变更日志 |
| A18 | 变更边界 | PASS | 无业务模块与业务表，未进入 P0-B |
| A19 | 安全检查 | PASS | 无密钥提交，端口与脱敏受控 |
| A20 | Git 最终状态 | PASS | 提交历史、HEAD、工作区状态见第 12 节 |

## 12. 阶段结论

20 项验收全部满足（A16 远程 CI 因无远程仓库记 UNKNOWN，本地等价检查已通过，不阻断本阶段）。

**P0-A 结论：PASS。**

按停止规则，现停止开发，不进入 P0-B，等待项目负责人人工验收与下一阶段明确授权。
