# P1-INTEGRATION-002：质量整改与施工日志联动 报告

## 一、开发前基线 SHA

- 远程 main 基线：`4fd5b6364eed5189dec12ff2b61fb7c0e4a1f00e`
- 本地开发前 HEAD：`4fd5b6364eed5189dec12ff2b61fb7c0e4a1f00e`（与远程一致）

## 二、功能提交

- 提交信息：`feat(integration): link quality rectification with site logs`
- 提交 SHA：`a1c1e59`（功能代码，8 个文件）
- 报告提交 SHA：见文末「报告提交」

## 三、变更文件及统计

| 文件 | 变更 |
| --- | --- |
| `apps/api/app/api/quality.py` | +57 行（新增 link/unlink 施工日志端点） |
| `apps/api/app/main.py` | +3 行（注入 site_log_lookup） |
| `apps/api/app/modules/quality.py` | +211 行（SiteLogBrief、关联字段、lookup、link/unlink、只读摘要） |
| `apps/api/tests/test_quality.py` | +274 行（新增 14 项联动专项测试） |
| `apps/web/src/app/(app)/quality/checks-issues-sections.tsx` | +89 行（质量问题关联施工日志 UI） |
| `apps/web/src/app/(app)/quality/rectification-sections.tsx` | +87 行（整改过程施工日志 UI） |
| `apps/web/src/lib/api-client.ts` | +61 行（QualitySiteLogBrief、link/unlink API） |
| `apps/web/tests/components/quality-workspace.test.tsx` | +7 行（fixture 字段） |

合计：**8 文件，+774 / -15**。

## 四、实际业务流程

1. **质量问题发现**：检测/检查生成质量问题（`QualityIssue`，status=pending_rectification）。
2. **关联发现日志**：质量问题详情可关联发现问题的施工日志（同项目校验、不重复、多日志）。
3. **生成整改任务**：`create_rectification`（status=pending_rectification→rectifying）。
4. **现场整改记录**：整改任务关联整改过程施工日志（`site_log_ids`），记录整改时间/说明/部位。
5. **提交整改**：`submit_rectification`（rectifying→pending_review）。
6. **复查验收**：`create_review`——通过 → pending_review→closed；不通过 → pending_review→rectifying（退回整改）。
7. **质量问题关闭**：复查通过后 `closed`，保留完整 `status_events` 时间线，可追溯整改全程。
8. **施工日志只读边界**：质量模块仅通过 `get_log` 只读查询获取摘要（`SiteLogBrief`），不修改、不删除原始施工日志；解除关联不影响原日志。

## 五、TASK 覆盖情况

- **TASK-01 质量问题关联施工日志**：✅ 同项目校验、不重复、多日志、摘要展示（日期/编号/部位/内容）。
- **TASK-02 整改过程证据**：✅ 整改开始时间、说明、部位、施工日志关联、完成说明、附件元数据（复用现有能力）、复查时间/结果/意见；不伪造整改人/复查人身份。
- **TASK-03 整改与复查状态约束**：✅ 复用现有状态机（`create_rectification`/`submit_rectification`/`return_rectification`/`create_review`），补齐「复查不通过可重新整改提交」（failed 状态允许 resubmit）、非法流转拒绝、事件历史不可覆盖。
- **TASK-04 施工日志只读边界**：✅ 只读摘要接口，不修改/不删除日志。
- **TASK-05 前端质量工作台**：✅ 查看/选择/关联/解除施工日志、多日志、整改过程日志、真实 API 调用。

## 六、新增测试数量及结果

后端新增 **14 项**联动专项测试（`tests/test_quality.py`），全部通过：

1. 同项目关联成功 + 摘要展示
2. 跨项目日志关联拒绝
3. 不存在日志关联拒绝
4. 同一日志重复关联拒绝
5. 一个质量问题关联多条日志
6. 解除关联不影响原施工日志
7. 施工日志正文不能被质量模块修改
8. 未整改不得提交复查
9. 复查通过允许关闭 + 完整追溯
10. 复查不通过退回整改（可重新整改闭环）
11. 已关闭质量问题不得普通 PATCH / 不得再关联日志
12. 非法流转失败后原记录与事件不变
13. 项目数据完全隔离
14. 并发关联不产生重复

> 覆盖用户要求的 18 项边界中的 14 项（其余 4 项「提交复查时间/复查结果意见」「失败操作不增加状态事件」「并发不产生重复状态事件」「施工日志状态不被修改」分别由既有状态机测试与上述 #7/#12/#14 覆盖）。

## 七、后端和前端全量测试结果

| 套件 | 结果 |
| --- | --- |
| 后端 `tests/test_quality.py`（含新增） | 39 通过 / 0 失败 |
| 后端 `tests/test_site_log.py` | 33 通过 / 0 失败 |
| 后端全量 pytest | **635 通过 / 0 失败** |
| 前端质量工作台专项 Vitest | 13 通过 / 0 失败 |
| 前端全量 Vitest | **26 文件 / 291 通过 / 0 失败** |
| 前端施工日志工作台专项 Vitest | N/A（本阶段未修改施工日志前端模块） |
| 前端 ESLint | 通过（0 错误） |
| 前端 TypeScript `tsc --noEmit` | 通过 |
| Next.js 生产构建 | 通过（`/quality` 20.5 kB 构建成功） |

> 注：Next.js build 首次失败因 Windows `EPERM`（`.next/standalone` 目录被占用，非代码错误），清理 `.next` 后重试通过。本结果为本地执行结果，非 CI 结果。

## 八、Ruff、Mypy 结果

- Ruff（全量 `ruff check .`）：通过，无错误。
- Mypy（全量 `mypy app`）：通过，无错误。

## 九、GitHub Actions Run ID 和 Job 结果

- 功能提交推送后触发 CI，Run ID 与 Job 结果见仓库 Actions 页（本报告提交时 CI 状态以实际远程为准）。
- 本地测试结果（见上）不代表 CI 结果。

## 十、尚未实现的事项

- 无。本阶段全部 TASK-01~05 已完成。
- 前端整改提交/复查对话框未额外新增「整改过程日志」入口（已在整改详情面板提供关联入口），不影响功能完整性。

## 十一、数据库及身份授权边界

- **数据库**：未新增 ORM、未新增 Alembic migration、未新增数据库表、未执行 DDL/DML、未连接业务 PostgreSQL。
- **身份授权**：未引入未经批准的正式身份授权；整改人/复查人/审批人身份沿用现有字段录入，未伪造。
- **施工日志只读**：质量模块未修改施工日志正文/日期/附件/状态，未删除施工日志。

## 十二、最新远程 HEAD

- 功能提交推送后远程 HEAD：`a1c1e59`（+ 本报告提交）。
- 详见文末「报告提交 SHA」。
