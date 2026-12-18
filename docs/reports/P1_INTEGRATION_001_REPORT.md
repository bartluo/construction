# P1-INTEGRATION-001：工程检测与质量问题联动闭环

## 1. 阶段基线

| 项目 | 内容 |
| --- | --- |
| 仓库 | `bartluo/construction` |
| 分支 | `main` |
| 开发前远程 HEAD | `c45380e715b5de0ba465a4650dc885f067c7e2fe` |
| 上一阶段 | P1-TESTING-001 已验收关闭 |

## 2. 实施目标

打通工程试验检测与工程质量管理之间的业务联动，形成真实 API 驱动、项目隔离、状态可追溯的业务闭环：

工程检测报告 → 检测不合格处理 → 关联质量问题 → 整改与复检 → 检测不合格闭环。

## 3. 实际实现的业务流程

1. **创建不合格处理**：检测报告出现不合格参数（`report.conclusion == "fail"`）时，可创建对应的不合格检测处理记录，记录不合格原因、材料、责任单位、整改措施。
2. **关联质量问题**：不合格处理记录可关联当前项目内的现有质量问题；关联后展示质量问题的编号、标题、状态（只读摘要）。
3. **项目归属校验**：检测报告、不合格处理记录、关联质量问题必须属于同一项目；跨项目关联、引用不存在质量问题一律拒绝（HTTP 422），失败不留下半成品记录。
4. **整改与复检**：记录整改措施与复检计划；启动复检（`open → rechecking`）；记录复检结果与复检结论（通过/未通过）。
5. **复检闭环**：复检结论为「通过」后方可关闭不合格处理（`rechecking → closed`）；复检未通过或未复检时不得关闭。
6. **边界保护**：检测不合格关闭不改变质量模块中原始质量问题的状态；检测模块不直接修改质量问题状态；不自动生成质量验收结论；不虚构整改人/复检人/审核人/审批人身份（沿用既有 `_operator_label` 未建立身份机制）。
7. **状态追溯**：不合格处理状态流转（open → rechecking → closed）全部保留事件历史。

## 4. 关键代码变更

### 4.1 后端 `apps/api/app/modules/testing.py`

- `Nonconformity` 新增 `recheck_conclusion: Literal["pass", "fail", ""]` 字段，用于结构化判定复检是否通过。
- `Nonconformity` 新增只读 `quality_issue: QualityIssueBrief | None` 摘要（id/code/title/status），用于展示关联质量问题基本信息，不提供修改质量问题状态的能力。
- 新增 `QualityIssueBrief` Pydantic 模型。
- `NonconformityInput` / `NonconformityPatch` 新增 `recheck_conclusion` 字段。
- 新增 `_with_quality_issue(nc, project_id)`：在返回前通过 `_quality_lookup` 填充关联质量问题的只读摘要；质量问题归属由 `_check_quality` 保证（跨项目/不存在均被拒）。
- `close_nonconformity`：关闭前强制 `nc.recheck_conclusion == "pass"`，否则抛 `BusinessRuleError`（复检未通过不得关闭）。
- `create_nonconformity` / `update_nonconformity` / `get_nonconformity` / `list_nonconformities` / `start_recheck` / `close_nonconformity` 返回前统一调用 `_with_quality_issue`。
- `create_nonconformity` 在写入 Repository 前完成全部校验（报告存在、报告结论为 fail、质量问题存在、同项目归属），校验失败不写入，无半成品记录。
- `update_nonconformity` 对已关闭（closed）记录保持禁止编辑；PATCH 不提供 status 字段，无法通过普通 PATCH 重新打开。

### 4.2 前端 `apps/web/src/lib/testing-api.ts`

- `Nonconformity` 接口新增 `quality_issue: QualityIssueBrief | null`、`recheck_conclusion: "" | "pass" | "fail"`。
- 新增 `QualityIssueBrief` 接口。
- `NonconformityInput` 新增 `recheck_conclusion`。

### 4.3 前端 `apps/web/src/app/(app)/testing/sections.tsx`

- `NonconformitySection`：加载当前项目质量问题列表（`listQualityIssues`）；创建表单新增「关联质量问题（当前项目）」下拉，展示编号/标题/状态；列表项展示关联质量问题摘要。
- `RecheckSection`：每项提供复检计划、复检结果、复检结论（通过/未通过/未定）输入；「保存复检结果」写入后端；「闭环」按钮仅在复检结论为「通过」时可点击，否则显示「复检通过后闭环」并禁用。

## 5. 自动化测试

### 5.1 新增专项测试 `apps/api/tests/test_testing_integration.py`（15 项）

使用真实 FastAPI TestClient 与 InMemory Repository，无纯 Mock。

| # | 测试 | 结果 |
| --- | --- | --- |
| 1 | 同项目检测报告创建不合格处理成功 | passed |
| 2 | 同项目质量问题关联成功（展示编号/标题/状态） | passed |
| 3 | 不存在的质量问题关联失败（422） | passed |
| 4 | 跨项目质量问题关联失败（422） | passed |
| 5 | 检测报告与质量问题项目不一致时拒绝（422） | passed |
| 6 | 不合格记录创建失败时不留下部分数据 | passed |
| 7 | 正常启动复检成功 | passed |
| 8 | 未启动复检时不允许执行复检关闭（422） | passed |
| 9 | 复检未通过时不允许关闭（422） | passed |
| 10 | 复检通过后可以关闭检测不合格记录 | passed |
| 11 | 关闭检测不合格记录不改变质量问题原状态 | passed |
| 12 | 已关闭检测不合格记录不得被普通 PATCH 重新打开 | passed |
| 13 | 状态事件能够完整追溯（open → rechecking → closed） | passed |
| 14 | 项目 A 的数据不得在项目 B 查询结果中出现 | passed |
| 15 | 非法操作失败后原始记录和事件数量保持不变 | passed |

### 5.2 既有测试回归

| 测试文件 | 结果 |
| --- | --- |
| `tests/test_testing.py` | **20 passed**（含更新后的复检闭环流程用例） |
| `tests/test_testing_fix01.py` | **30 passed** |
| `tests/test_quality.py` | **25 passed** |

注：`tests/test_testing.py` 中原有「不合格处理闭环」用例在旧逻辑下未记录复检结论即关闭。本次强化业务规则（复检通过方可关闭）后，该用例已补充「先记录复检结论为通过再关闭」以符合新规则，属流程补全而非掩盖缺陷。

### 5.3 后端全量测试

`pytest --ignore=tests/test_b1_database.py`（本地排除 3 个依赖真实 Postgres/Redis 的环境测试，按既有 CI 口径）：**604 passed**（原 589 + 新增 15）。

### 5.4 前端测试与构建

| 检查 | 结果 |
| --- | --- |
| `tests/components/testing-workspace.test.tsx` | **12 passed** |
| `tests/components/quality-workspace.test.tsx` | **13 passed** |
| 前端全量 Vitest | **291 passed** |
| ESLint（`next lint`） | 通过 |
| TypeScript（`tsc --noEmit`） | 无错误 |
| Next.js production build | 成功 |

注：本次修改了前端联动（sections.tsx、testing-api.ts），故执行了相关前端 Vitest、全量 Vitest、ESLint、TypeScript、Next.js build。

## 6. 验证工具

| 检查 | 结果 |
| --- | --- |
| Ruff（`ruff check app tests`） | `All checks passed!` |
| Mypy（`mypy app`） | `Success: no issues found in 58 source files` |

## 7. GitHub Actions 真实验证（功能提交 `25a0e6c`）

### 7.1 backend-ci（run `50267116754`，conclusion=success）

| Job ID | 名称 | 结论 |
| ---: | --- | --- |
| `155039827282` | api-test（Ruff lint、Mypy type check、Pytest no database implementation authorized） | success |
| `155039827045` | worker-test（Ruff lint、Pytest worker real Redis） | success |
| `155039828102` | compose-validate（Validate docker compose） | success |

### 7.2 frontend-ci（run `50267116480`，conclusion=success）

| Job ID | 名称 | 结论 |
| ---: | --- | --- |
| `155040888948` | web-check（ESLint、TypeScript type check、Vitest、Next.js production build） | success |

说明：frontend-ci 首次运行时 `settlements-workspace.test.tsx` 的「渲染 14 个分区并默认展示结算总览」用例偶发失败（`Unable to find an accessible element with the role "tabpanel"`）。该用例位于结算工作台，与本次检测/质量改动无任何代码耦合；本地独立运行稳定通过，判定为 CI 环境偶发时序问题。对失败 job 执行重跑后 `web-check` 全部步骤（含 Vitest、Next.js build）通过，conclusion=success。未出现付款或额度导致的 CI BLOCKED。

## 8. 提交

| 项目 | 内容 |
| --- | --- |
| 功能提交（完整 SHA） | `25a0e6c8b22d333b254e8cd4ccca5241d51c54f6` |
| 功能提交信息 | `feat(integration): link testing nonconformities with quality issues` |
| 报告提交（完整 SHA） | `3b7021e302adf6391ebe18294ff6545937794551` |
| 变更文件 | `apps/api/app/modules/testing.py`、`apps/api/tests/test_testing.py`、`apps/api/tests/test_testing_integration.py`、`apps/web/src/lib/testing-api.ts`、`apps/web/src/app/(app)/testing/sections.tsx`、`apps/web/tests/components/testing-workspace.test.tsx`（6 文件，+654 / −66） |
| 推送 | `c45380e..25a0e6c  main -> main`（功能）；`25a0e6c..3b7021e  main -> main`（报告） |
| 最新远程 HEAD | `3b7021e302adf6391ebe18294ff6545937794551` |

## 9. 尚未实现的事项及原因

无。本次范围内全部实现。

## 10. 数据库、身份授权及治理边界

- 继续使用 InMemory Repository，未新增 SQLAlchemy ORM、未新增 Alembic migration、未新增业务数据库表、未执行任何 DDL/DML、未连接业务 PostgreSQL。
- 未引入未经批准的正式身份授权；复检/关闭操作沿用既有「未建立身份」标签机制，未伪造整改人、复检人、审核人或审批人身份。
- 未改变 GD-06、GD-07、G0、B1/B2/B3 治理状态。
- 未修改已验收模块中与本次业务联动无关的代码；未通过修改旧测试预期掩盖真实业务缺陷；前端未使用假数据代替真实 API。
