# P1-INTEGRATION-008 施工日志与施工设备管理双向联动

## 一、基线

- 用户指定基线：`76ea6e8725c4a1e1101217f9244b15a4f7b9c026`
- 执行前 `git fetch origin` 后核对：`origin/main` 与本地 HEAD 一致，实际基线即上述 SHA，未覆盖他人提交。
- 分支：`main`
- 上一阶段 P1-INTEGRATION-007 已由负责人批准关闭，本阶段未重复审计或改写其交付内容。

## 二、功能提交

- 功能提交 SHA：`39a2983fa031d16e9537f4a032c9bc4eb1935d19`
- 提交信息：`feat(integration): link site logs with equipment records`
- 报告提交：本文件所在提交（`docs(reports): add equipment site log integration report`），SHA 见推送后的 `git log`。

## 三、修改文件清单

| 文件 | 说明 |
| --- | --- |
| `apps/api/app/modules/equipment.py` | 新增 `SiteLogEquipmentUsage` 摘要、`Equipment.site_log_usages`、`SiteLogEquipmentUsageLookup` 协议；`get_equipment` / `archive` 锁外装配只读摘要 |
| `apps/api/app/main.py` | 新增 `build_equipment_usage_lookup(app)`，在 `create_app()` 中真实装配至 `InMemoryEquipmentRepository` |
| `apps/api/app/modules/equipment.py` / 测试 | 无设备台账/费用写入 |
| `apps/api/tests/test_equipment_site_log_link.py` | 新增 12 项真实仓储 + 真实 `create_app()` 专项测试 |
| `apps/api/tests/test_site_log.py` | 对齐既有断言：设备详情新增只读 `site_log_usages`，档案本身仍不得被写入修改 |
| `apps/web/src/lib/api-client.ts` | 新增 `SiteLogEquipmentUsage` 类型，`Equipment.site_log_usages` 字段 |
| `apps/web/src/app/(app)/equipment/assets-sections.tsx` | 设备档案详情新增「施工日志投入记录」表格、空状态、显式加载错误与来源日志链接 |
| `apps/web/tests/components/equipment-workspace.test.tsx` | 新增 5 项前端专项测试，设备 mock 增加新字段 |

合计 7 个文件（含新增测试文件），+514 / -4。

## 四、业务实现说明

### 后端

- 新增只读摘要 `SiteLogEquipmentUsage`，字段包含：`site_log_id`、`log_no`、`log_date`、
  `construction_location`、`equipment_id`、`equipment_name`、`equipment_no`、`machine_shift`、
  `usage_hours`、`work_status`、`fault_status`、`remark`。
- `Equipment` 增加只读 `site_log_usages`；`get_equipment` 与 `archive` 均返回该摘要，接口路径与请求结构不变。
- `main.py` 中 `build_equipment_usage_lookup` 只访问 `site_log_repository.list_raw_logs(project_id)`，
  按 `record.equipment_id == equipment_id` 精确匹配；只统计当前项目、显式关联设备 ID 的投入记录，
  自由文本设备记录不会归属到设备档案。
- 施工日志删除、解除关联、记录更新后，摘要下一次查询即按最新原始快照重新计算，不缓存、不残留。
- 不修改施工日志、设备档案、正式使用台账、维修记录或费用数据；不生成台班费、维修费或结算数据。

### 前端

- 设备档案详情面板新增「施工日志投入记录」区域：日期、日志编号、施工地点、设备名称、设备编号、
  使用台班、使用时长、工作状态、故障情况、备注、来源日志入口。
- 有关联时展示表格；无关联时显示「暂无关联的施工日志投入记录。」；
  档案加载失败时展示后端真实错误且不伪造空数据。
- 来源日志入口跳转 `/site-logs?logId=<site_log_id>`，复用已验收的施工日志深链逻辑。
- 未重构设备模块，未改变设备正式使用、维修、检查、进退场流程。

## 五、锁安全与深拷贝设计

- `InMemoryEquipmentRepository.get_equipment` / `archive`：先在 Equipment 锁内取得设备对象深拷贝并释放锁，
  再调用 SiteLog Lookup；Equipment 锁内不调用任何 SiteLog 查询。
- `build_equipment_usage_lookup` 调用 `list_raw_logs`，后者在 SiteLog 锁内完成快照深拷贝并返回，
  调用方拿到的已是独立副本；SiteLog 锁内不调用 Equipment Lookup。
- Lookup 延迟解析 `app.state.site_log_repository`，规避仓储初始化顺序问题；Lookup 缺失时安全降级为空列表。
- 设备详情通过 `model_copy(update={"site_log_usages": usages}, deep=True)` 返回，外部修改摘要无法污染仓储内部对象。
- 未产生双仓储锁嵌套或递归调用；并发写入与详情查询专项测试通过。

## 六、专项测试

### 后端（12 项，全部通过）

文件：`apps/api/tests/test_equipment_site_log_link.py`，真实 `InMemorySiteLogRepository`、
真实 `InMemoryEquipmentRepository`、真实 `create_app()`，无 Mock 主流程。

1. 设备投入记录成功关联同项目设备。
2. 设备详情能够反向查询施工日志投入摘要。
3. 多条施工日志关联同一设备时摘要准确。
4. 多设备关联时摘要不会混淆。
5. 自由文本设备记录不会进入设备详情摘要。
6. 跨项目设备和日志数据严格隔离（含不存在设备 404）。
7. 修改设备投入记录后反向摘要正确更新。
8. 解除设备关联后反向摘要正确消失。
9. 不修改设备正式使用台账。
10. 不修改设备档案、维修记录、设备费用。
11. 并发写入与详情查询不会死锁（20 秒超时保护）。
12. 返回摘要为深拷贝，外部修改不能污染仓储数据。

### 前端（5 项，全部通过）

文件：`apps/web/tests/components/equipment-workspace.test.tsx`

1. 设备详情投入摘要展示与来源入口。
2. 空状态展示。
3. 加载失败展示真实错误且不伪造空数据。
4. 多条记录展示。
5. 来源施工日志跳转携带正确编码的日志 ID。

## 七、全量验证结果

| 项目 | 结果 |
| --- | --- |
| 后端新增专项测试 | 12 passed |
| `tests/test_site_log.py` + `tests/test_equipment.py` | 全部通过（与专项合计 124 passed） |
| 后端全量 pytest | 全部通过（沿用既有数据库测试限制：跳过 `test_infra_connections.py`、`test_b1_database.py` 及 health 真实依赖用例） |
| Ruff | All checks passed |
| Mypy | Success: no issues found in 58 source files |
| 前端全量 Vitest | 323 passed（26 个测试文件） |
| ESLint | No ESLint warnings or errors |
| TypeScript type check | 通过 |
| Next.js production build | 通过 |

## 八、GitHub Actions 实际结果

| Workflow | Run ID | 结果 | Jobs |
| --- | --- | --- | --- |
| backend-ci | `50470250240` | success | `api-test` success、`worker-test` success、`compose-validate` success |
| frontend-ci | `50470250265` | success | `web-check` success |

以上 Run 均对应功能提交 `39a2983`，CI 结果以 GitHub Actions 实际返回为准，非本地结果冒充。

## 九、治理边界确认

- 继续使用 InMemory Repository；未新增 ORM、Alembic migration、业务数据库表；未执行 DDL/DML。
- 未连接业务 PostgreSQL 执行写操作。
- 未改变 GD-06 = DEFER、GD-07 = HOLD、G0 = HOLD、B1/B2/B3 = NOT AUTHORIZED 的治理状态。
- 未修改已验收关闭的其他业务模块；施工日志设备投入仍是现场记录快照，不作为正式设备台班或费用结算依据。

## 十、未完成事项及风险

- 无未完成功能项。
- 风险提示：当前为 InMemory 实现，服务重启后施工日志与设备档案数据丢失；该限制为既有架构约束，本阶段未改变。
- 设备详情摘要随日志快照实时计算，若未来改为持久化仓储，需重新评估跨仓储查询性能与索引策略。

完成后等待负责人验收，不自行宣布阶段正式关闭。
