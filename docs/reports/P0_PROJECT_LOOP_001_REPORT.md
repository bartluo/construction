# P0-PROJECT-LOOP-001 实施报告

状态：代码、本地检查和相关 CI 已完成。本报告不代表正式身份认证、权限授权或持久化交付。

## 实际功能与 API 契约

项目演示 API：`GET /api/v1/projects`（`search`、`status`、`page` 从 1 开始、`limit` 1～100；兼容 `cursor`）、`POST /api/v1/projects`、`GET /api/v1/projects/{project_id}`、`PATCH /api/v1/projects/{project_id}`。另提供演示项目删除接口 `DELETE /api/v1/projects/{project_id}`。项目字段为 `code`、`name`、`status`、`start_date`、`end_date`、`description`；响应含 `id`、`created_at`、`updated_at`。重复编号返回 409，日期逆序或无效参数返回 422。

成员演示 API：`GET /api/v1/projects/{project_id}/members`（支持 `search`、`page`、`limit`、`cursor`）、`POST /api/v1/projects/{project_id}/members`、`DELETE /api/v1/projects/{project_id}/members/{member_id}`；另提供 `PATCH /api/v1/projects/{project_id}/members/{member_id}` 修改角色和状态。成员录入 `name`、`role`、`status`，响应含 `id`、`project_id` 与时间戳。不存在的项目/成员返回 404。成功响应为 `{data,request_id,notice}`，列表另含 `page`（`limit`、`has_more`、`next_cursor`、`page`、`total`、`total_pages`）；错误为 `{error:{code,message,details},request_id}`。

前端项目页通过统一 API Client 发出真实 HTTP 请求，支持列表搜索/筛选/分页、加载/空数据/失败与重试、新建、详情、编辑、成员搜索/添加/移除及角色/状态展示和修改。API 失败不显示操作成功。前端和 API 均显著声明演示性质。

## Repository 与限制

项目模块以 `ProjectRepository` 接口隔离 `InMemoryProjectRepository` 实现；每个 FastAPI 应用实例持有独立内存仓储，进程运行期间跨请求保留数据，**重启后丢失**，多进程之间不共享。当前演示接口没有真实身份认证、用户身份解析或正式权限授权；请勿用于真实或敏感业务数据。后续 PostgreSQL Repository 仅在获得独立正式授权后另行实施。

**数据库未触碰：本任务未连接本地业务 PostgreSQL，未访问或修改既有九张业务表，未引用九表 ORM，未执行 Alembic、迁移、DDL、DML、downgrade，未修改 RLS、角色或权限。** 后端 CI 原有迁移及真实数据库测试步骤与本任务禁止事项冲突，因此本次调整为非数据库 pytest；历史迁移与历史提交保持原样。GD-06=DEFER，GD-07=HOLD，G0=HOLD，B1/B2/B3 与 ORM/Alembic、DDL/DML=NOT AUTHORIZED。

## 本地检查（2026-12-14）

- `apps/api/.venv/Scripts/ruff.exe check app tests`：通过。
- `apps/api/.venv/Scripts/mypy.exe app`：通过。
- `apps/api/.venv/Scripts/pytest.exe -v tests --ignore=tests/test_b1_database.py`：62 passed，2 条依赖弃用警告；演示项目测试覆盖 CRUD、搜索筛选分页、编号/日期校验、成员生命周期、错误结构、实例隔离与运行期状态。
- `pnpm --filter web lint`：通过，无 ESLint 警告或错误。
- `pnpm --filter web typecheck`：通过。
- `pnpm --filter web test`：9 文件、51 passed；覆盖 API Client 及项目交互。
- `pnpm --filter web build`：通过，`/projects` 已生成生产构建。初次沙箱运行清理既有 `.next/standalone` 遇到 EPERM；允许访问该目录后相同构建命令通过。

## CI 与交付记录

功能提交完整 SHA：`4b6640d166a10b26cdc84866cf9e66ccfeb7a624`。GitHub Actions [backend-ci Run 49221588911](https://github.com/bartluo/construction/actions/runs/49221588911)：success，`api-test`、`worker-test`、`compose-validate` 均成功；[frontend-ci Run 49221588756](https://github.com/bartluo/construction/actions/runs/49221588756)：success，`web-check` 成功。CI 仅运行非数据库后端测试，没有执行 Alembic 或数据库用例。最终完整交付 commit SHA 将随本报告更新提交后在交付消息记录；Git 无法在同一提交内容内记录其自身哈希。

## 未完成事项

真实身份认证、用户身份解析、权限控制、跨进程/重启持久化和 PostgreSQL Repository 均未实施，且不属于本次数据库授权范围。线上真实浏览器连接到实际后端服务的端到端验收尚未执行；已有 API 路由测试、API Client 测试及组件交互测试，但不得将其表述为线上验收。
