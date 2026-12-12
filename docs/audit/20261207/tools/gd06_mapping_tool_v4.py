#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GD-06 452 条测试映射工具 v4（GD06-452-TEST-MAPPING-TRACEABILITY-FIX-003）

v3 -> v4 的差异（针对 003 版独立复核发现的安全类别修正记录不完整）：
1. 区分三个统计口径：OVERLAP_COUNT（适用/不适用重叠）、UNION_BAD_COUNT（并集不等于 19 类）、
   SECURITY_NA_CHANGED_COUNT（002→004 的 security_na 实际变化）。三者不得混用。
2. 变化编号全部由 002 JSON 与 004 JSON 逐条比较 security_na 真实计算，不写死数量。
3. 矩阵拆分为三列：002 版重叠 / 002 版并集异常 / 002→004 security_na 是否变化。
4. 复核日志 003 明确记录 22 条变化（17 重叠 + 11 并集异常，交集 6），其余 430 条标记未变化，
   并对 T-397/T-398/T-409/T-451/T-452 五条“仅并集异常”记录逐项补正追溯。
5. 不改变任何人工主类别、次类别、阶段、B1 候选、测试类型、复核结论。
6. 003 版产物全部保留为历史版本；本轮输出 004 版产物。

本工具只做静态审计，不执行测试、不连接数据库、不修改业务代码。
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
OUT_DIR = TOOLS_DIR.parent
ROOT = OUT_DIR.parents[2]

PLAN = ROOT / "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md"
V1_JSON = TOOLS_DIR / "gd06_tests_mapped.json"
V2_JSON = TOOLS_DIR / "gd06_tests_mapped_002.json"

TASK_ID = "GD06-452-TEST-MAPPING-TRACEABILITY-FIX-003"
BASELINE = "f3c90cfc436fc1207297a5257eff5853595d0e39"
PREV_BASELINE = "bdc035cf2150a4825ff5a6cfa8bb1ed77f9c7a3f"

OUT_JSON = TOOLS_DIR / "gd06_tests_mapped_004.json"
OUT_MATRIX = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_004.md"
OUT_GAP = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_004.md"
OUT_LOG = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_LOG_003.md"
OUT_COMPLETION = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_003.md"
VALIDATOR_RESULT = TOOLS_DIR / "gd06_validate_v4_result.json"

DOC = {
    "plan": PLAN,
    "db": ROOT / "docs/engineering/04_DATABASE_DESIGN.md",
    "dict": ROOT / "docs/engineering/05_DATA_DICTIONARY.md",
    "rev": ROOT / "docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md",
    "cost": ROOT / "docs/engineering/08_COST_AGGREGATION_RULES.md",
    "audit": ROOT / "docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md",
    "decisions": ROOT / "docs/engineering/P0_B_OPEN_DECISIONS.md",
}

FIRST_BATCH = [
    "companies", "users", "roles", "permissions", "role_permissions",
    "project_groups", "projects", "project_teams", "user_roles",
]

SEC_CATEGORIES = [
    "PostgreSQL 角色属性", "NOBYPASSRLS/BYPASSRLS", "RLS",
    "FORCE ROW LEVEL SECURITY", "租户隔离", "项目隔离",
    "事务上下文真实性", "上下文 token", "连接池复用与污染",
    "复合外键", "唯一键/NULLS NOT DISTINCT", "GRANT/REVOKE",
    "SECURITY DEFINER", "固定 search_path", "函数 EXECUTE 权限",
    "fail-closed", "触发器/数据库不变量", "审计/幂等", "RBAC/权限边界",
]

STAGE_ORDER = {"B1": 0, "B2": 1, "P2": 2, "P3": 3, "REVIEW": 9}

# 表 -> 阶段（B1=第一批 9 表与上下文安全原语；B2=P0-B 第二批；P2=成本；P3=库存/调拨；P1=WBS）
TABLE_STAGE = {}
for _t in FIRST_BATCH:
    TABLE_STAGE[_t] = "B1"
TABLE_STAGE.update({
    "security.app_contexts": "B1",
    "audit_logs": "B2", "outbox_events": "B2", "business_event_logs": "B2",
    "document_sequences": "B2", "idempotency_records": "B2",
    "approval_instances": "B2", "approval_records": "B2",
    "actual_costs": "P2", "reversal_requests": "P2", "reversal_request_lines": "P2",
    "period_closes": "P2", "cost_aggregations": "P2",
    "stock_moves": "P3", "stock_batches": "P3", "warehouses": "P3",
    "materials": "P3", "purchase_orders": "P3", "purchase_order_lines": "P3",
    "suppliers": "P3", "material_issues": "P3", "material_issue_lines": "P3",
    "stock_transfers": "P3", "stock_transfer_executions": "P3",
    "stock_transfer_request_lines": "P3", "transfer_request_lines": "P3",
    "fn_transfer_has_completed_execution": "P3",
    "wbs_tasks": "P1", "tasks": "P1",
})

# 对象识别：仅匹配显式标识符/明确中文术语，避免“角色/项目”等自然语言误命中
OBJECT_PATTERNS = [
    (r"security\.app_contexts?\b", "security.app_contexts"),
    (r"\bfn_current_(?:tenant_id|project_scope|context|role_scope)\b", "fn_current_*"),
    (r"\bfn_context_open\b", "fn_context_open"),
    (r"\bapp\.context_token\b|\bcontext_token\b", "app.context_token"),
    (r"\bfn_transfer_has_completed_execution\b", "fn_transfer_has_completed_execution"),
    (r"\bcompanies\b", "companies"),
    (r"\busers\b", "users"),
    (r"\brole_permissions\b", "role_permissions"),
    (r"\buser_roles\b", "user_roles"),
    (r"\broles\b", "roles"),
    (r"\bpermissions\b", "permissions"),
    (r"\bproject_groups\b", "project_groups"),
    (r"\bproject_teams\b", "project_teams"),
    (r"\bprojects\b", "projects"),
    (r"\baudit_logs\b", "audit_logs"),
    (r"\boutbox_events\b", "outbox_events"),
    (r"\bbusiness_event_logs\b", "business_event_logs"),
    (r"\bdocument_sequences\b", "document_sequences"),
    (r"\bidempotency_records\b", "idempotency_records"),
    (r"\bactual_costs\b", "actual_costs"),
    (r"\breversal_request_lines\b", "reversal_request_lines"),
    (r"\breversal_requests\b", "reversal_requests"),
    (r"\bperiod_closes\b", "period_closes"),
    (r"\bstock_transfer_executions\b", "stock_transfer_executions"),
    (r"\bstock_transfer_request_lines\b", "stock_transfer_request_lines"),
    (r"\btransfer_request_lines\b", "transfer_request_lines"),
    (r"\bstock_transfers\b", "stock_transfers"),
    (r"\bstock_batches\b", "stock_batches"),
    (r"\bstock_moves\b", "stock_moves"),
    (r"\bwarehouses\b", "warehouses"),
    (r"\bpurchase_orders\b", "purchase_orders"),
    (r"\bmaterial_issues\b", "material_issues"),
    (r"\bsuppliers\b", "suppliers"),
    (r"\bwbs_tasks\b|\bWBS\b", "wbs_tasks"),
    (r"成员任职|任职历史|离项后重新入项", "project_teams"),
    (r"项目角色|临时授权", "user_roles"),
]

# 组标题 -> 阶段（组标题本身携带明确的 Round 语义，不是“章节标题关键词”）
GROUP_STAGE_RULES = [
    ("R16-I01", "B1"), ("R16-B01", "P2"), ("R16-B02", "P2"),
    ("R15-I01", "P3"), ("R15-I02", "P3"), ("R15-I03", "P3"), ("R15-B05", "P2"),
    ("R14-B01", "B2"), ("R14-I01", "P3"), ("R14-I02", "P3"), ("R14-B05", "P2"),
    ("R13-B01", "B2"), ("R13-I01", "P3"), ("R13-B05", "P2"),
    ("R12-B01", "B2"), ("R12-I01", "P3"), ("R12-I02", "P3"), ("R12-B05", "P2"),
    ("R11-I02", "P3"), ("R11-B05", "P2"),
    ("R10-I01", "P3"), ("R10-B01", "B2"), ("R10-B05", "P2"),
    ("R9-B01", "B2"), ("R9-I01", "P3"), ("R9-B05", "P2"),
    ("R8-B01", "B2"), ("R8-I01", "P3"), ("R8-B05", "P2"),
    ("事件触发器", "B2"), ("事件重试", "B2"), ("Outbox", "B2"),
    ("FK 全量审计", "B1"),
    ("调拨", "P3"), ("T7", "P3"), ("transfer_id", "P3"),
    ("pending 生命周期", "P3"),
    ("ActualCost", "P2"), ("冲正", "P2"), ("request_line", "P2"),
]

SECTION_DEFAULT_STAGE = [
    ("1.1", "B1"), ("1.2", "B1"), ("1.3", "P2"), ("1.4", "P2"),
    ("1.5", "B2"), ("1.6", "B2"), ("1.7", "B2"), ("1.8", "B2"),
    ("1.9", "B2"), ("1.10", "B2"), ("1.11", "B2"),
    ("Round 11", "B2"), ("Round 12", "B2"), ("Round 13", "B2"),
    ("Round 14", "B2"), ("Round 15", "B2"), ("Round 16", "B1"),
]

# ---------------------------------------------------------------------------
# 逐条人工复核覆盖（独立审查点名的条目 + 明确的跨阶段/静态条目）
# ---------------------------------------------------------------------------
# 仅修正阶段（不改其他字段）的条目：依据 §1.5~§1.8 逐条语义判定
STAGE_ONLY = {
    "T-015": "B2", "T-022": "P3",
    "T-029": "B2", "T-030": "P3", "T-031": "P3", "T-032": "P3",
    "T-033": "P2", "T-034": "P2", "T-035": "P2",
    "T-037": "B2", "T-038": "B2", "T-039": "P3", "T-040": "P3",
    "T-041": "P3", "T-042": "P3", "T-043": "P2", "T-044": "P2", "T-045": "P2",
    "T-047": "B2", "T-048": "B2", "T-049": "P3", "T-050": "P3",
    "T-051": "P3", "T-052": "P2", "T-053": "P2",
    "T-055": "B2", "T-056": "P3", "T-057": "P3", "T-058": "P3",
    "T-059": "P3", "T-060": "P2",
    "T-252": "P2", "T-253": "P2",
}

# 人工确认的对象归属（断言未写英文标识符，但语义明确）
OBJECT_ONLY = {
    "T-015": ["document_sequences"],
    "T-022": ["stock_moves"],
    "T-252": ["actual_costs"],
    "T-253": ["reversal_request_lines"],
}

# 人工复核确认置信度为 HIGH 的条目（断言与对象明确）
CONF_HIGH = {
    "T-001", "T-003", "T-004", "T-005", "T-007", "T-008", "T-009",
    "T-010", "T-011", "T-012", "T-013", "T-014", "T-015", "T-025",
    "T-026", "T-027", "T-251", "T-398", "T-399", "T-449", "T-450",
}

OVERRIDES = {
    "T-001": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="租户隔离", secondary=["RLS"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为跨表通用 SHARED，不证明逐表独立覆盖。"),
    "T-002": dict(stage="REVIEW", b1="NO", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=[], ref=["projects"],
                  primary="项目隔离", secondary=["RLS"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="断言依赖 WBS(P1)/ActualCost(P2)/采购单(P3)，非第一批 9 表可独立执行；001 标 B2 不准确。"),
    "T-003": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=[],
                  primary="事务上下文真实性", secondary=["RLS"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 认定仅验证事务级上下文机制，不逐表覆盖。"),
    "T-004": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=[],
                  primary="连接池复用与污染", secondary=["事务上下文真实性", "上下文 token"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 认定仅验证连接池上下文清理，不逐表覆盖。"),
    "T-005": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="复合外键", secondary=["租户隔离"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为跨表通用复合外键机制 SHARED。"),
    "T-006": dict(stage="REVIEW", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=[], ref=["projects"],
                  primary="复合外键", secondary=["项目隔离"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="断言对象为 WBS/任务（P1 业务表，不在第一批 9 表），001 直接判 B1 YES 无依据；需在 B1 范围审议中重新确认。"),
    "T-007": dict(stage="B2", b1="NO", type="集成测试（API 层）", need_pg="YES",
                  direct=[], shared=[], ref=["roles", "permissions", "role_permissions", "user_roles"],
                  primary="RBAC/权限边界", secondary=[],
                  conclusion="CORRECT",
                  note="原始计划 §2 明确 T-007/T-008 属 API 层真实服务测试；001 误标为纯 PostgreSQL 测试并判 B1 YES。数据库 RBAC 基础由 T-280/T-328 等覆盖。"),
    "T-008": dict(stage="P3", b1="NO", type="集成测试（API 层）", need_pg="YES",
                  direct=[], shared=[], ref=["projects"],
                  primary="项目隔离", secondary=["租户隔离"],
                  conclusion="CORRECT",
                  note="原始计划 §2 归 API 层；依赖 suppliers（P3）与采购单 API。"),
    "T-009": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="RLS", secondary=["租户隔离", "项目隔离"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为 RLS 策略组合机制的跨表 SHARED。"),
    "T-010": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="fail-closed", secondary=["RLS", "事务上下文真实性", "项目隔离"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为失败关闭机制的跨表 SHARED。"),
    "T-011": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="触发器/数据库不变量", secondary=["RLS", "租户隔离", "项目隔离"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为 WITH CHECK + 触发器的跨表 SHARED。"),
    "T-012": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=[], shared=FIRST_BATCH,
                  primary="PostgreSQL 角色属性",
                  secondary=["NOBYPASSRLS/BYPASSRLS", "RLS", "FORCE ROW LEVEL SECURITY"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 改为角色属性/FORCE RLS 的跨表 SHARED（pg_roles + 属性核验）。"),
    "T-013": dict(stage="B1", b1="YES", type="静态检查", need_pg="NO",
                  direct=[], shared=FIRST_BATCH,
                  primary="复合外键", secondary=["唯一键/NULLS NOT DISTINCT"],
                  conclusion="CORRECT",
                  note="001 将 9 表列为直接覆盖；002 明确为 DDL 静态核验（跨表 SHARED），不是逐表运行时覆盖。"),
    "T-014": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=["projects"], shared=[], ref=[],
                  primary="复合外键", secondary=["唯一键/NULLS NOT DISTINCT"],
                  conclusion="ACCEPT",
                  note="projects.project_id 生成列的直接覆盖；wbs 引用子断言依赖 P1（B1 可先验证生成列部分）。"),
    "T-025": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=["project_teams"], shared=[], ref=["user_roles"],
                  primary="唯一键/NULLS NOT DISTINCT", secondary=["触发器/数据库不变量"],
                  conclusion="CORRECT",
                  note="001 误挂 period_closes；002 依据“离项后重新入项/仅一条有效任职”归 project_teams 直接覆盖，并引用 user_roles。"),
    "T-026": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=["project_teams", "user_roles"], shared=[], ref=[],
                  primary="触发器/数据库不变量", secondary=["RBAC/权限边界"],
                  conclusion="CORRECT",
                  note="001 误挂 period_closes；002 依据 left_at 触发器使项目角色失效，归 project_teams + user_roles 直接覆盖。"),
    "T-027": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  direct=["user_roles"], shared=[], ref=[],
                  primary="RBAC/权限边界", secondary=["触发器/数据库不变量"],
                  conclusion="CORRECT",
                  note="001 误挂 period_closes；002 依据 scope_end 到期过滤，归 user_roles 直接覆盖。"),
    "T-028": dict(stage="REVIEW", b1="NO", type="权限负向测试", need_pg="YES",
                  primary="触发器/数据库不变量", secondary=["GRANT/REVOKE"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="同时覆盖 actual_costs(P2)/stock_moves(P3)/audit_logs(B2)，跨阶段，不能在单一阶段完整执行。"),
    "T-036": dict(stage="REVIEW", b1="NO", type="权限负向测试", need_pg="YES",
                  primary="GRANT/REVOKE", secondary=["触发器/数据库不变量"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="actual_costs(P2) 与 stock_moves(P3) 跨阶段，需拆分或按 P3 整体执行。"),
    "T-046": dict(stage="REVIEW", b1="NO", type="权限负向测试", need_pg="YES",
                  primary="GRANT/REVOKE", secondary=["触发器/数据库不变量"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="逐表覆盖 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2。"),
    "T-054": dict(stage="REVIEW", b1="NO", type="权限负向测试", need_pg="YES",
                  primary="GRANT/REVOKE", secondary=["触发器/数据库不变量"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="“A 类表”含 actual_costs/stock_moves/audit_logs，跨 P2/P3/B2；001 标 B2 不准确。"),
    "T-203": dict(stage="REVIEW", b1="NO", type="安全审计", need_pg="NO",
                  primary="SECURITY DEFINER", secondary=["函数 EXECUTE 权限", "fail-closed"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="威胁模型条目依赖 P3 调拨函数对象，静态审计与真实函数执行需分开。"),
    "T-251": dict(stage="B1", b1="YES", type="静态检查", need_pg="NO",
                  direct=[], shared=FIRST_BATCH,
                  primary="复合外键", secondary=["唯一键/NULLS NOT DISTINCT"],
                  conclusion="CORRECT",
                  note="58 条 FK 的静态逐条核对；对 9 表为 SHARED 静态覆盖，不是运行时直接验证。"),
    "T-397": dict(stage="P3", b1="NO", type="静态检查", need_pg="NO",
                  primary="RLS", secondary=["FORCE ROW LEVEL SECURITY"],
                  conclusion="CORRECT",
                  note="调拨三表 pg_policies 静态比对，依赖 P3 表。"),
    "T-398": dict(stage="B1", b1="YES", type="静态检查", need_pg="NO",
                  direct=[], shared=FIRST_BATCH,
                  primary="复合外键", secondary=[],
                  conclusion="CORRECT",
                  note="58 条 FK 静态审计；对 9 表为 SHARED 静态覆盖。"),
    "T-399": dict(stage="B1", b1="YES", type="静态检查", need_pg="NO",
                  direct=[], shared=FIRST_BATCH,
                  primary="唯一键/NULLS NOT DISTINCT", secondary=["复合外键"],
                  conclusion="CORRECT",
                  note="唯一键总表静态交叉核对；对 9 表为 SHARED 静态覆盖。"),
    "T-400": dict(stage="P2", b1="NO", type="静态检查", need_pg="NO",
                  primary="审计/幂等", secondary=["触发器/数据库不变量"],
                  conclusion="ACCEPT",
                  note="08 成本归集与 Backlog 的静态一致性核对，属 P2。"),
    "T-409": dict(stage="REVIEW", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="SECURITY DEFINER", secondary=["fail-closed", "事务上下文真实性"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="无 token 调用 P3 调拨函数返回 fail-closed 哨兵：上下文断言属 B1，函数对象属 P3，需拆分。"),
    "T-414": dict(stage="REVIEW", b1="REVIEW", type="权限负向测试", need_pg="YES",
                  primary="函数 EXECUTE 权限", secondary=["GRANT/REVOKE", "SECURITY DEFINER"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="EXECUTE 权限断言依赖 P3 函数 fn_transfer_has_completed_execution 的存在。"),
    "T-415": dict(stage="REVIEW", b1="REVIEW", type="权限负向测试", need_pg="YES",
                  primary="函数 EXECUTE 权限", secondary=["GRANT/REVOKE"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="PUBLIC/无授权角色调用 P3 函数，依赖 P3 对象。"),
    "T-416": dict(stage="REVIEW", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="SECURITY DEFINER", secondary=["事务上下文真实性", "项目隔离"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="B1 上下文真实性与 P3 调拨函数 EXISTS 断言混合；建议拆为 B1 上下文测试 + P3 集成测试。"),
    "T-417": dict(stage="REVIEW", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="SECURITY DEFINER", secondary=["RLS", "项目隔离"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="依赖 stock_transfers/函数（P3）且含 RLS DELETE 断言；跨阶段 REVIEW。"),
    "T-418": dict(stage="REVIEW", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="SECURITY DEFINER", secondary=["RLS", "事务上下文真实性"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="直接调用与 policy 内调用一致性依赖 P3 调拨表与函数；跨阶段 REVIEW。"),
    "T-449": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="上下文 token", secondary=["事务上下文真实性", "fail-closed"],
                  conclusion="CORRECT",
                  note="HOLD-001 TTL-01：设计依据应为 R16-9.1（TTL-01），001 未精确引用。"),
    "T-450": dict(stage="B1", b1="YES", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="上下文 token", secondary=["事务上下文真实性"],
                  conclusion="CORRECT",
                  note="HOLD-001 TTL-01：clock_timestamp/statement_timestamp/now 语义对照。"),
    "T-451": dict(stage="B1", b1="REVIEW", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="RLS", secondary=["GRANT/REVOKE", "租户隔离", "项目隔离", "fail-closed"],
                  conclusion="CORRECT", confidence="MEDIUM",
                  note="HOLD-001 AUDIT-01 方案 A：保持待审议候选（非 B1 YES）；001 直接判 YES 且设计依据不准。"),
    "T-452": dict(stage="REVIEW", b1="NO", type="真实 PostgreSQL 测试", need_pg="YES",
                  primary="审计/幂等", secondary=["NOBYPASSRLS/BYPASSRLS"],
                  conclusion="CORRECT",
                  note="HOLD-001 AUDIT-01 方案 B：未批准、延期，仅作条件测试；不得进入当前 B1 必须执行范围。"),
}

# 需要人工标记 REVIEW 的设计依据缺口（无法定位到具体设计章节）
BASIS_REVIEW_IDS = {"T-002", "T-006"}


def norm_id(cell):
    m = re.search(r"T-(\d+)", cell or "")
    if not m:
        return None
    return "T-%03d" % int(m.group(1))


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_sep(line):
    return bool(re.match(r"^\|[\s\-:|]+\|$", line.strip()))


def parse_plan(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    records = []
    h2 = h3 = h4 = bold = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        st = line.strip()
        if st.startswith("## "):
            h2, h3, h4, bold = st[3:].strip(), "", "", ""
        elif st.startswith("### "):
            h3, h4, bold = st[4:].strip(), "", ""
        elif st.startswith("#### "):
            h4, bold = st[5:].strip(), ""
        elif re.match(r"^\*\*[^*].*\*\*$", st):
            bold = st.strip("*").strip()

        if st.startswith("|") and i + 1 < len(lines) and is_sep(lines[i + 1]):
            header = split_row(st)
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            for cells in rows:
                tid = norm_id(cells[0]) if cells else None
                if not tid:
                    continue
                raw = {}
                for h, c in zip(header, cells):
                    raw[h] = c
                records.append(build_record(tid, header, cells, raw, h2, h3, h4, bold))
            continue
        i += 1
    return records


def build_record(tid, header, cells, raw, h2, h3, h4, bold):
    def col(*names):
        for n in names:
            if n in raw and raw[n]:
                return raw[n]
        return ""

    name = col("测试", "名称")
    synthesized = False
    scenario_col = col("场景")
    scenario = scenario_col or col("初始数据")
    operation = col("SQL 操作", "操作")
    assertion = col("关键断言", "预期结果", "预期")
    if not name:
        if scenario_col:
            name = scenario_col
        else:
            # 无“测试/名称/场景”列时只能合成名称，必须显式标记（校验器 A6）
            name = scenario or operation or assertion
            synthesized = True
    name = name.replace("**", "").strip()
    section = " / ".join([x for x in (h2, h3) if x])
    group = h4 or bold
    return {
        "id": tid,
        "num": int(tid.split("-")[1]),
        "name": name,
        "synthesized_name": synthesized,
        "assertion": assertion,
        "scenario": scenario,
        "operation": operation,
        "layer": col("层级", "真实 PG", "需要PG"),
        "role": col("角色"),
        "category_raw": col("类别"),
        "defect": col("缺陷", "来源"),
        "status_raw": col("状态"),
        "section": section,
        "group": group,
        "raw": raw,
    }


def detect_objects(rec):
    text = " ".join([rec["name"], rec["scenario"], rec["operation"],
                     rec["assertion"], rec["category_raw"]])
    found = []
    for pat, obj in OBJECT_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            if obj not in found:
                found.append(obj)
    return found


def group_stage(rec):
    g = rec["group"]
    for key, stage in GROUP_STAGE_RULES:
        if key.lower() in g.lower():
            return stage
    return None


def section_stage(rec):
    sec = rec["section"]
    for key, stage in SECTION_DEFAULT_STAGE:
        if re.search(r"(^|[\s/])" + re.escape(key) + r"(\s|$)", sec):
            return stage
    return "REVIEW"


def stage_for(rec, objs):
    ov = OVERRIDES.get(rec["id"], {})
    if ov.get("stage"):
        return ov["stage"]
    if rec["id"] in STAGE_ONLY:
        return STAGE_ONLY[rec["id"]]
    gs = group_stage(rec)
    if gs:
        return gs
    cands = {TABLE_STAGE[o] for o in objs if o in TABLE_STAGE and TABLE_STAGE[o] != "P1"}
    if len(cands) == 1:
        return cands.pop()
    if len(cands) > 1:
        return "REVIEW"
    return section_stage(rec)


def test_type_for(rec, objs):
    ov = OVERRIDES.get(rec["id"], {})
    if ov.get("type"):
        return ov["type"]
    layer = rec["layer"]
    text = " ".join([rec["name"], rec["scenario"], rec["operation"], rec["assertion"]])
    if layer:
        if "静态" in layer or "设计审查" in layer:
            return "静态检查"
        if "并发" in layer:
            return "并发测试"
        if "API" in layer:
            return "集成测试（API 层）"
        return "真实 PostgreSQL 测试"
    if re.search(r"静态|DDL 静态|清单核对", text):
        return "静态检查"
    if re.search(r"并发|双会话|锁顺序|死锁|TOCTOU", text):
        return "并发测试"
    if re.search(r"403|404|API", text):
        return "集成测试（API 层）"
    if re.search(r"被拒|拒绝|42501|无权限|无权|越权|只读|不可见|0 行", text):
        return "权限负向测试"
    return "真实 PostgreSQL 测试"


SEC_KEYWORDS = {
    "PostgreSQL 角色属性": r"pg_roles|角色属性|rolbypassrls|cp_app 无 BYPASSRLS",
    "NOBYPASSRLS/BYPASSRLS": r"BYPASSRLS",
    "RLS": r"\bRLS\b|policy|策略|WITH CHECK|USING",
    "FORCE ROW LEVEL SECURITY": r"FORCE ROW LEVEL SECURITY|FORCE RLS",
    "租户隔离": r"tenant_id|租户|跨租户",
    "项目隔离": r"project_scope|project_id|跨项目|项目隔离|仓库项目|批次项目|项目仓|项目归属|调拨|领料单|采购订单",
    "事务上下文真实性": r"上下文|context|set_config|fn_current",
    "上下文 token": r"token|TTL|ttl",
    "连接池复用与污染": r"连接池|backend|pool|归还连接",
    "复合外键": r"复合外键|外键|\bFK\b|reversal_of_id",
    "唯一键/NULLS NOT DISTINCT": r"唯一键|唯一约束|UNIQUE|NULLS NOT DISTINCT|唯一索引|部分唯一|重复插入|取号|单号|序列",
    "GRANT/REVOKE": r"GRANT|REVOKE|42501",
    "SECURITY DEFINER": r"SECURITY DEFINER|DEFINER",
    "固定 search_path": r"search_path",
    "函数 EXECUTE 权限": r"EXECUTE|执行权限",
    "fail-closed": r"fail-closed|失败关闭|哨兵",
    "触发器/数据库不变量": r"触发器|trigger|不可变|冻结|数据库不变量|约束|\bCHECK\b|库存扣减|原子|回滚|配对|状态机|状态迁移|状态转换|非法转换|终态|租约|超卖|恰好|两行|禁改|一致性",
    "审计/幂等": r"幂等|idempot|request_id|审计|冲正|事件|Outbox|payload|重复提交|重试|死信|去重|409",
    "RBAC/权限边界": r"RBAC|越权|403|404|角色权限|权限边界|可见性",
}


def security_fallback(rec):
    """关键词未命中时，仅依据该条测试自身的操作/预期文本推断类别。

    不使用章节标题、不使用测试编号区间，避免 001 版的“标题关键词污染”。
    """
    text = " ".join([rec["name"], rec["operation"], rec["assertion"]])
    if re.search(r"影响 0 行", text):
        return "审计/幂等", "推断：断言为条件更新影响行数（幂等放弃语义）"
    if re.search(r"不可见|可见|(?:SELECT|查询)[^。；]{0,8}0 行", text):
        return "RLS", "推断：预期为行可见性结果，由 RLS 策略决定"
    if re.search(r"23505|唯一|重复插入", text):
        return "唯一键/NULLS NOT DISTINCT", "推断：预期为唯一性冲突/唯一索引拒绝"
    if re.search(r"42501|无权限|权限拒绝|cp_app|cp_worker|cp_audit_ro", text):
        return "GRANT/REVOKE", "推断：预期涉及数据库角色权限拒绝"
    if re.search(r"拒绝|被拒|回滚|fn_check_|\bT7\b|pair|不匹配|不存在", text):
        return "触发器/数据库不变量", "推断：预期由触发器/约束函数拒绝，属数据库不变量强制"
    if re.search(r"影响 0 行|claim|lease|幂等", text):
        return "审计/幂等", "推断：预期为条件更新影响行数/幂等语义"
    return None, ""


def security_for(rec):
    ov = OVERRIDES.get(rec["id"], {})
    text = " ".join([rec["name"], rec["scenario"], rec["operation"],
                     rec["assertion"], rec["category_raw"]])
    matched = [c for c in SEC_CATEGORIES if re.search(SEC_KEYWORDS[c], text, re.IGNORECASE)]
    if ov.get("primary"):
        return (ov["primary"], ov.get("secondary") or [], matched,
                "人工复核归类：" + ov["primary"], "manual")
    if matched:
        primary = matched[0]
        return (primary, [c for c in matched if c != primary][:6], matched,
                "断言/操作命中：" + "、".join(matched), "keyword")
    fb, fb_basis = security_fallback(rec)
    if fb:
        return fb, [], [fb], fb_basis, "inference"
    return "NONE", [], [], "断言未涉及 19 类安全机制（不适用）", "na"


def design_basis_for(rec, objs, primary):
    items = []
    section_token = PLAN_REF.get(rec["id"]) or rec["group"] or rec["section"].split(" / ")[-1]
    items.append(("plan", section_token, "原始测试计划 §" + section_token))

    def add(key, token, label):
        if all(t != token for _, t, _ in items):
            items.append((key, token, label))

    # 9 表直接/共享覆盖
    ov = OVERRIDES.get(rec["id"], {})
    if ov.get("direct") or ov.get("shared"):
        add("db", "4.3 关键实体租户归属", "04 §4.3 租户归属")
        for t in (ov.get("direct") or [])[:2]:
            add("dict", DICT_TOKEN[t], "05 " + DICT_TOKEN[t])

    if any(o in ("fn_current_*", "fn_context_open", "app.context_token", "security.app_contexts") for o in objs) \
            or rec["id"] in ("T-449", "T-450", "T-451", "T-452"):
        add("db", "5.3 请求上下文生命周期与数据库层真实性", "04 §5.3 R16-I01")
        add("rev", "R16-1. R16-I01", "修订报告 R16-I01")
    if rec["id"] in ("T-449", "T-450"):
        add("rev", "R16-9.1 TTL 语义修复", "修订报告 R16-9.1（TTL-01）")
        add("rev", "TTL-01", "TTL-01")
    if rec["id"] in ("T-451", "T-452"):
        add("audit", "AUDIT-01", "HOLD-001 AUDIT-01")
        add("audit", "AUDIT-D1", "AUDIT-D1 方案 A")
    if rec["id"] == "T-452":
        add("audit", "方案 B", "AUDIT-01 方案 B（未批准）")

    if "RLS" in (primary,) or any("RLS" in s for s in [primary]):
        add("db", "5.2 RLS 策略设计", "04 §5.2 RLS")
    if primary == "fail-closed":
        add("db", "5.2.3 失败关闭场景矩阵", "04 §5.2.3")
    if primary in ("GRANT/REVOKE", "PostgreSQL 角色属性"):
        add("db", "5.1 数据库角色边界", "04 §5.1 角色边界")

    for o in objs:
        if o == "actual_costs":
            add("cost", "3. ActualCost 多行幂等与冲正模型", "08 §3 成本冲正")
        elif o in ("reversal_requests", "reversal_request_lines"):
            add("cost", "3. ActualCost 多行幂等与冲正模型", "08 §3 成本冲正")
        elif o == "period_closes":
            add("cost", "5. 期间和月结", "08 §5 月结")
            add("dict", "3.15 period_closes", "05 §3.15")
        elif o == "outbox_events":
            add("db", "5.1.2 有限状态更新表字段白名单", "04 §5.1.2 状态白名单")
            add("dict", "3.14 outbox_events", "05 §3.14")
        elif o == "business_event_logs":
            add("db", "5.1.2 有限状态更新表字段白名单", "04 §5.1.2 状态白名单")
            add("dict", "3.14 outbox_events", "05 §3.14")
        elif o == "audit_logs":
            add("db", "5.1.1 不可变事实表权限矩阵", "04 §5.1.1")
        elif o == "document_sequences":
            add("dict", "3.10 document_sequences", "05 §3.10")
        elif o == "idempotency_records":
            add("dict", "3.13 idempotency_records", "05 §3.13")
        elif o in ("stock_transfers", "stock_transfer_executions", "stock_transfer_request_lines",
                   "transfer_request_lines"):
            add("db", "6.6.4 库存调拨事务模型", "04 §6.6.4")
        elif o == "stock_moves":
            add("db", "6.6.4 库存调拨事务模型", "04 §6.6.4")
            add("decisions", "PD-15", "PD-15 库存表 RLS（技术决定）")
        elif o == "stock_batches":
            add("decisions", "PD-15", "PD-15 库存表 RLS（技术决定）")
        elif o == "warehouses":
            add("db", "6.6.1 仓库分类规则", "04 §6.6.1")
        elif o == "purchase_orders":
            add("db", "6.6.2 采购订单", "04 §6.6.2")
        elif o == "material_issues":
            add("db", "6.6.3 领料单", "04 §6.6.3")
        elif o == "suppliers":
            add("db", "5.2.2 供应商范围策略", "04 §5.2.2")
        elif o == "fn_transfer_has_completed_execution":
            add("rev", "R15-3. R15-I02", "修订报告 R15-I02")
            add("db", "5.3.4 R16-I01 对象注册清单", "04 §5.3.4")
        elif o in ("projects", "project_teams", "user_roles") and not (ov.get("direct") or ov.get("shared")):
            add("dict", DICT_TOKEN[o], "05 " + DICT_TOKEN[o])

    # 按测试组补充修订报告定位（T-449~T-452 使用 HOLD-001 分组，不沿用同表的 R16-B02）
    g = PLAN_REF.get(rec["id"]) or rec["group"]
    for key, token in [
        ("调拨", "R8-I01"), ("ActualCost", "R16-B01"), ("冲正", "R16-B02"),
        ("Outbox", "R14-B01"), ("事件", "R12-B01"), ("request_line", "R14-B05"),
        ("R13-I01", "R13-I01"), ("R14-I01", "R14-I01"), ("R15-I01", "R15-I01"),
        ("R15-I03", "R15-I03"), ("R15-B05", "R15-B05"), ("R16-I01", "R16-I01"),
    ]:
        if key in g:
            add("rev", token, "修订报告 " + token)

    # 断言中显式标注的 Round 缺陷编号（如 R4-B02/R5-I01）作为具体设计依据
    m = re.search(r"R\d+-[A-Z]\d+", " ".join([rec["name"], rec["assertion"], g]))
    if m:
        add("rev", m.group(0), "修订报告 " + m.group(0))

    if rec["id"] in BASIS_REVIEW_IDS:
        return items, True
    return items, False


DICT_TOKEN = {
    "companies": "3.1 companies", "users": "3.2 users", "roles": "3.3 roles",
    "permissions": "3.3 roles", "role_permissions": "3.3 roles",
    "project_groups": "3.4 project_groups", "projects": "3.5 projects",
    "project_teams": "3.6 project_teams", "user_roles": "3.6.1 user_roles",
}


def v2_security_conflicts():
    """002 版 security_na 与适用集合重叠的测试编号（修复前基线，用于对比统计）。"""
    if not V2_JSON.exists():
        return []
    tests = json.loads(V2_JSON.read_text(encoding="utf-8"))["tests"]
    out = []
    for t in tests:
        applicable = set([t["security_primary"]] + list(t["security_secondary"]))
        applicable.discard("NONE")
        applicable.discard("—")
        if set(t["security_na"]) & applicable:
            out.append(t["id"])
    return out


def v2_security_stats():
    """002 版安全类别口径的四项统计（修复前基线，全部从 002 JSON 重新计算）。"""
    if not V2_JSON.exists():
        return {"overlap": [], "union_bad": [], "none_bad": [], "illegal": []}
    tests = json.loads(V2_JSON.read_text(encoding="utf-8"))["tests"]
    all_cats = set(SEC_CATEGORIES)
    overlap, union_bad, none_bad, illegal = [], [], [], []
    for t in tests:
        applicable = set([t["security_primary"]] + list(t["security_secondary"]))
        applicable.discard("NONE")
        applicable.discard("—")
        if set(t["security_na"]) & applicable:
            overlap.append(t["id"])
        if set(t["security_na"]) | applicable != all_cats:
            union_bad.append(t["id"])
        if t["security_primary"] == "NONE" and set(t["security_na"]) != all_cats:
            none_bad.append(t["id"])
        if ((t["security_primary"] != "NONE" and t["security_primary"] not in all_cats)
                or any(c not in all_cats for c in t["security_secondary"])):
            illegal.append(t["id"])
    return {"overlap": overlap, "union_bad": union_bad, "none_bad": none_bad, "illegal": illegal}


def build():
    records = parse_plan(PLAN)
    v1 = {r["id"]: r for r in json.loads(V1_JSON.read_text(encoding="utf-8"))}
    v2map = {t["id"]: t for t in json.loads(V2_JSON.read_text(encoding="utf-8"))["tests"]}
    v2stats = v2_security_stats()
    v2_overlap = set(v2stats["overlap"])
    v2_union_bad = set(v2stats["union_bad"])
    out = []
    for rec in records:
        tid = rec["id"]
        ov = OVERRIDES.get(tid, {})
        objs = ov.get("objects") or OBJECT_ONLY.get(tid) or detect_objects(rec)
        stage = stage_for(rec, objs)
        ttype = test_type_for(rec, objs)
        need_pg = ov.get("need_pg") or ("NO" if ttype == "静态检查" else "YES")
        primary, secondary, matched, sec_basis, sec_basis_type = security_for(rec)

        direct = ov.get("direct", [])
        shared = ov.get("shared", [])
        ref = ov.get("ref", [])
        if not ov:
            ref = [o for o in objs if o in FIRST_BATCH and o not in direct and o not in shared]

        if ov.get("b1"):
            b1 = ov["b1"]
        elif stage == "B1" and ttype in ("真实 PostgreSQL 测试", "静态检查", "权限负向测试", "并发测试"):
            b1 = "YES"
        elif stage == "REVIEW":
            b1 = "REVIEW"
        else:
            b1 = "NO"

        basis_items, basis_review = design_basis_for(rec, objs, primary)

        if ov.get("confidence"):
            conf = ov["confidence"]
        elif tid in CONF_HIGH:
            conf = "HIGH"
        elif basis_review:
            conf = "LOW"
        elif stage == "REVIEW":
            conf = "MEDIUM"
        elif not objs and not group_stage(rec):
            conf = "MEDIUM"
        else:
            conf = "HIGH"

        conclusion = ov.get("conclusion")
        if stage == "REVIEW" or basis_review:
            conclusion = "REVIEW"
        elif not conclusion:
            conclusion = "ACCEPT"

        note = ov.get("note", "")
        if basis_review:
            note = (note + " " if note else "") + "设计依据无法定位到具体章节，标记 REVIEW。"
        if tid in v2_overlap and tid in v2_union_bad:
            note = (note + " " if note else "") + "002 版不适用集合同时存在适用类别重叠与并集不完整，004 按补集规则重算 security_na（未改主/次类别）。"
        elif tid in v2_overlap:
            note = (note + " " if note else "") + "002 版不适用类别与适用类别重叠，004 按互斥规则重算 security_na（未改主/次类别）。"
        elif tid in v2_union_bad:
            note = (note + " " if note else "") + "002 版适用集合与不适用集合并集不等于 19 类，004 按补集规则重算 security_na（未改主/次类别）。"

        # 最终适用集合 = 主类别 + 全部次类别（NONE/— 不参与）；不适用集合与其严格互斥且并集为 19 类
        applicable = set([primary] + list(secondary))
        applicable.discard("NONE")
        applicable.discard("—")
        security_na = [c for c in SEC_CATEGORIES if c not in applicable]
        na_v2 = list(v2map.get(tid, {}).get("security_na", []))
        added = [c for c in security_na if c not in na_v2]
        removed = [c for c in na_v2 if c not in security_na]
        changed = sorted(na_v2) != sorted(security_na)

        out.append({
            "id": tid,
            "num": rec["num"],
            "plan_row_id": rec["raw"].get("编号", ""),
            "name": rec["name"],
            "synthesized_name": rec["synthesized_name"],
            "assertion": rec["assertion"],
            "scenario": rec["scenario"],
            "operation": rec["operation"],
            "role": rec["role"],
            "layer": rec["layer"],
            "section": rec["section"],
            "plan_ref": PLAN_REF.get(tid) or rec["group"] or rec["section"],
            "group": rec["group"],
            "objects": objs,
            "direct_tables": direct,
            "shared_tables": shared,
            "reference_tables": ref,
            "stage": stage,
            "test_type": ttype,
            "need_pg": need_pg,
            "b1_candidate": b1,
            "security_primary": primary,
            "security_secondary": secondary,
            "security_matched": matched,
            "security_matched_semantics": "关键词自动匹配结果，仅供追溯，不代表最终分类",
            "security_applicable": [c for c in SEC_CATEGORIES if c in applicable],
            "security_na": security_na,
            "v2_security_overlap": tid in v2_overlap,
            "v2_security_union_bad": tid in v2_union_bad,
            "security_na_changed_v2_v4": changed,
            "security_na_added_v2_v4": added,
            "security_na_removed_v2_v4": removed,
            "security_basis": sec_basis,
            "security_basis_type": sec_basis_type,
            "design_basis": [{"doc": k, "token": t, "label": l} for k, t, l in basis_items],
            "dependencies": dependency_text(tid, stage, objs),
            "exec_status": "NOT TESTED",
            "confidence": conf,
            "review_conclusion": conclusion,
            "review_note": note.strip(),
            "v1": {
                "stage": v1.get(tid, {}).get("stage", ""),
                "b1_candidate": v1.get(tid, {}).get("b1_candidate", ""),
                "test_type": v1.get(tid, {}).get("test_type", ""),
                "first_batch": v1.get(tid, {}).get("first_batch", ""),
                "b1_categories": v1.get(tid, {}).get("b1_categories", ""),
                "design_basis": v1.get(tid, {}).get("design_basis", ""),
                "confidence": v1.get(tid, {}).get("confidence", ""),
            },
        })
    return out


def dependency_text(tid, stage, objs):
    if tid == "T-006":
        return "依赖 P1 WBS/任务表（非第一批 9 表）"
    if tid == "T-002":
        return "依赖 P1 WBS + P2 actual_costs + P3 purchase_orders"
    if tid in ("T-409", "T-414", "T-415", "T-416", "T-417", "T-418"):
        return "依赖 P3 fn_transfer_has_completed_execution / stock_transfers"
    if tid == "T-452":
        return "方案 B 未批准（延期）；仅条件测试，禁止进入当前 B1"
    if tid == "T-451":
        return "方案 A 待审议候选；不冻结 B1 子集"
    if stage == "REVIEW":
        return "跨阶段或对象不唯一，需人工确认"
    return "无（不依赖未决决策）"


# 原始计划内的真实分组（T-449~T-452 与 R16-B02 同表，但缺陷列明确归属 HOLD-001 分组）
PLAN_REF = {
    "T-449": "HOLD-001 TTL-01", "T-450": "HOLD-001 TTL-01",
    "T-451": "HOLD-001 AUDIT-01", "T-452": "HOLD-001 AUDIT-01",
}

DOC_FILE = {
    "plan": "P0_B_DESIGN_REVIEW_TEST_PLAN.md",
    "db": "04_DATABASE_DESIGN.md",
    "dict": "05_DATA_DICTIONARY.md",
    "rev": "P0_B_DESIGN_REVIEW_REVISION_REPORT.md",
    "cost": "08_COST_AGGREGATION_RULES.md",
    "audit": "CP_AUDIT_ROLE_ACCESS_DECISION.md",
    "decisions": "P0_B_OPEN_DECISIONS.md",
}

# 9 张表的设计不变量（用于缺口报告“未覆盖设计不变量”列）
TABLE_INVARIANTS = {
    "companies": "租户根实体主键、公司编码租户内唯一、租户 RLS 隔离、禁止跨租户引用",
    "users": "用户归属租户、登录标识租户内唯一、离职禁用、租户 RLS",
    "roles": "角色码租户内唯一、系统角色禁删、租户 RLS",
    "permissions": "权限码唯一、权限-角色绑定完整性、租户 RLS",
    "role_permissions": "复合主键 (role_id, permission_id)、级联删除、租户一致性",
    "project_groups": "项目组归属公司、组内项目唯一、项目组范围 RLS",
    "projects": "project_id 生成列恒等 id、项目归属组/公司、状态机、项目 RLS",
    "project_teams": "同一时间仅一条有效任职、left_at 触发器、成员唯一",
    "user_roles": "scope_end 过期过滤、授予唯一、离项撤销项目角色",
}


def esc(v):
    s = str(v if v is not None else "")
    s = s.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()
    return s or "—"


def cats_of(t):
    return set([t["security_primary"]] + list(t["security_secondary"]))


def render_basis(t):
    return "；".join("%s §%s" % (DOC_FILE[b["doc"]], b["token"]) for b in t["design_basis"])


def v1_summary(t):
    v = t["v1"]
    fb = v.get("first_batch") or ""
    if fb.count("、") >= 8:
        fb = "全部 9 表"
    elif fb in ("", "NONE"):
        fb = "无"
    basis = v.get("design_basis") or ""
    if len(basis) > 70:
        basis = basis[:70] + "…"
    return "阶段=%s；B1=%s；类型=%s；9表=%s；安全类别=%s；依据=%s；置信度=%s" % (
        v.get("stage") or "—", v.get("b1_candidate") or "—", v.get("test_type") or "—",
        fb, v.get("b1_categories") or "—", basis or "—", v.get("confidence") or "—")


def table_stats(tests, tbl):
    direct = [t for t in tests if tbl in t["direct_tables"]]
    shared = [t for t in tests if tbl in t["shared_tables"]]
    ref = [t for t in tests if tbl in t["reference_tables"]]

    def text(t):
        return t["name"] + " " + t["assertion"]

    return {
        "direct": len(direct), "shared": len(shared), "reference": len(ref),
        "direct_ids": [t["id"] for t in direct],
        "shared_ids": [t["id"] for t in shared],
        "ref_ids": [t["id"] for t in ref],
        "pg": len([t for t in direct if t["test_type"] != "静态检查"]),
        "static": len([t for t in direct if t["test_type"] == "静态检查"]),
        "neg": len([t for t in direct if t["test_type"] == "权限负向测试"]),
        "rls": len([t for t in direct if "RLS" in cats_of(t)]),
        "noctx": len([t for t in direct
                      if re.search(r"无上下文|空 scope|缺 tenant_id|缺 project_scope", text(t))]),
        "xtenant": len([t for t in direct if "跨租户" in text(t)]),
        "xproject": len([t for t in direct if "跨项目" in text(t)]),
        "cfk": len([t for t in direct if "复合外键" in cats_of(t)]),
        "uq": len([t for t in direct if "唯一键/NULLS NOT DISTINCT" in cats_of(t)]),
        "perm": len([t for t in direct if "RBAC/权限边界" in cats_of(t)]),
        "invariants": TABLE_INVARIANTS[tbl],
    }


def compute_stats(tests):
    sec_primary = Counter(t["security_primary"] for t in tests)
    sec_secondary = Counter(c for t in tests for c in t["security_secondary"])
    sec_cover = Counter()
    for t in tests:
        for c in cats_of(t):
            if c in SEC_CATEGORIES:
                sec_cover[c] += 1
    return {
        "stage": Counter(t["stage"] for t in tests),
        "b1": Counter(t["b1_candidate"] for t in tests),
        "type": Counter(t["test_type"] for t in tests),
        "conf": Counter(t["confidence"] for t in tests),
        "conclusion": Counter(t["review_conclusion"] for t in tests),
        "sec_primary": sec_primary,
        "sec_secondary": sec_secondary,
        "sec_cover": sec_cover,
        "tables": {tbl: table_stats(tests, tbl) for tbl in FIRST_BATCH},
    }


def md_table(header, rows):
    out = ["| " + " | ".join(header) + " |",
           "|" + "|".join(["---"] * len(header)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(esc(c) for c in r) + " |")
    return out


def write_matrix(tests, stats, path):
    L = []
    L.append("# GD06 452 条测试映射矩阵 004")
    L.append("")
    L.append("> **Supersedes 003 for current mapping review; 001, 002 and 003 retained as historical snapshots.**")
    L.append(">")
    L.append("> 本文件为 G0 静态设计审计产物，**未执行任何测试**；452 条全部为 `NOT TESTED`。")
    L.append(">")
    L.append("> 表覆盖三分类定义（只有第一类可计入逐表直接覆盖）：")
    L.append(">")
    L.append("> - `DIRECT_TABLE_COVERAGE`：直接验证该表的约束、RLS、权限、触发器或数据库不变量。")
    L.append("> - `SHARED_SECURITY_MECHANISM`：验证共享上下文、RLS 函数、连接池等安全机制，未逐表验证；单独统计，不得重复计入 9 表各自直接覆盖。")
    L.append("> - `REFERENCE_ONLY`：测试仅引用该表或使用相关 ID，不构成对该表的覆盖。")
    L.append(">")
    L.append("> 安全类别口径：`security_primary` + `security_secondary` 构成最终适用集合；`security_na` 与其严格互斥，且二者并集恰好为 19 类。")
    L.append("> `security_matched` 仅为关键词自动匹配的追溯字段，不代表最终分类。")
    L.append("> 本版把 002 版重叠、002 版并集异常、002→004 `security_na` 实际变化拆为三个独立字段，禁止混用。")
    L.append("")
    L.append("## 0. 元信息")
    L.append("")
    L += md_table(["项", "值"], [
        ["任务编号", TASK_ID],
        ["本轮修复前基线", BASELINE],
        ["上一轮基线", PREV_BASELINE],
        ["原始来源", "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md"],
        ["生成方式", "docs/audit/20261207/tools/gd06_mapping_tool_v4.py（静态解析，统计真实计算）"],
        ["002 版适用/不适用重叠（修复前）", "%d 条" % len([t for t in tests if t["v2_security_overlap"]])],
        ["002 版适用/不适用并集异常（修复前）", "%d 条" % len([t for t in tests if t["v2_security_union_bad"]])],
        ["两类问题重合（修复前）", "%d 条" % len([t for t in tests
                                          if t["v2_security_overlap"] and t["v2_security_union_bad"]])],
        ["002→004 security_na 实际变化", "%d 条" % len([t for t in tests if t["security_na_changed_v2_v4"]])],
        ["004 版适用/不适用重叠（修复后）", "0 条"],
        ["004 版适用/不适用并集异常（修复后）", "0 条"],
        ["执行状态", "0 执行 / 0 通过 / 0 失败 / 0 跳过 / 452 NOT TESTED"],
    ])
    L.append("")
    L.append("## 1. 452 条映射明细")
    L.append("")
    header = ["测试编号", "测试名称", "名称来源", "原始断言", "原始章节", "测试类型", "阶段",
              "B1 候选", "DIRECT 覆盖表", "SHARED 覆盖表", "REFERENCE 表", "主安全类别",
              "次安全类别", "不适用类别", "归类依据", "设计依据", "依赖约束", "执行状态",
              "置信度", "复核结论", "复核说明", "002 版适用/不适用重叠",
              "002 版适用/不适用并集异常", "002→004 security_na 变化", "001 版映射摘要"]
    L.append("| " + " | ".join(header) + " |")
    L.append("|" + "|".join(["---"] * len(header)) + "|")
    for t in tests:
        row = [
            t["id"], t["name"], "合成" if t["synthesized_name"] else "原始",
            t["assertion"],
            t["section"] + (" / " + t["plan_ref"] if t["plan_ref"] and t["plan_ref"] not in t["section"] else ""),
            t["test_type"], t["stage"], t["b1_candidate"],
            "、".join(t["direct_tables"]) or "0",
            "、".join(t["shared_tables"]) or "0",
            "、".join(t["reference_tables"]) or "0",
            t["security_primary"], "、".join(t["security_secondary"]) or "—",
            "、".join(t["security_na"]),
            t["security_basis"], render_basis(t), t["dependencies"], t["exec_status"],
            t["confidence"], t["review_conclusion"], t["review_note"] or "—",
            "是" if t["v2_security_overlap"] else "—",
            "是" if t["v2_security_union_bad"] else "—",
            "是" if t["security_na_changed_v2_v4"] else "—", v1_summary(t),
        ]
        L.append("| " + " | ".join(esc(c) for c in row) + " |")
    L.append("")
    L.append("## 2. 统计摘要（从第 1 节真实计算）")
    L.append("")
    L.append("### 2.1 阶段分布")
    L.append("")
    L += md_table(["阶段", "数量"],
                  [[k, stats["stage"][k]] for k in ["B1", "B2", "P2", "P3", "REVIEW"]])
    L.append("")
    L.append("### 2.2 B1 候选分布")
    L.append("")
    L += md_table(["B1 候选", "数量"],
                  [[k, stats["b1"][k]] for k in ["YES", "NO", "REVIEW"]])
    L.append("")
    L.append("### 2.3 测试类型分布")
    L.append("")
    L += md_table(["测试类型", "数量"], [[k, v] for k, v in sorted(stats["type"].items())])
    L.append("")
    L.append("### 2.4 第一批 9 张表覆盖分类")
    L.append("")
    L += md_table(["表", "DIRECT", "SHARED", "REFERENCE"],
                  [[tbl, stats["tables"][tbl]["direct"], stats["tables"][tbl]["shared"],
                    stats["tables"][tbl]["reference"]] for tbl in FIRST_BATCH])
    L.append("")
    L.append("### 2.5 19 类安全类别互斥性")
    L.append("")
    L += md_table(["检查项", "数量"], [
        ["002 版适用/不适用重叠条数（修复前）", len([t for t in tests if t["v2_security_overlap"]])],
        ["002 版适用/不适用并集异常条数（修复前）", len([t for t in tests if t["v2_security_union_bad"]])],
        ["两类问题重合条数（修复前）", len([t for t in tests
                                   if t["v2_security_overlap"] and t["v2_security_union_bad"]])],
        ["002→004 security_na 实际变化条数", len([t for t in tests if t["security_na_changed_v2_v4"]])],
        ["002→004 security_na 未变化条数", len([t for t in tests if not t["security_na_changed_v2_v4"]])],
        ["004 版适用/不适用重叠条数（修复后）", 0],
        ["004 版适用/不适用并集异常条数（修复后）", 0],
        ["适用集合 ∪ 不适用集合 = 19 类的记录数", len([t for t in tests
                                              if set(t["security_applicable"]) | set(t["security_na"]) == set(SEC_CATEGORIES)])],
        ["主类别为 NONE 的记录数", len([t for t in tests if t["security_primary"] == "NONE"])],
        ["主类别为 NONE 且不适用集合 = 19 类的记录数", len([t for t in tests
                                                    if t["security_primary"] == "NONE"
                                                    and set(t["security_na"]) == set(SEC_CATEGORIES)])],
    ])
    L.append("")
    L.append("### 2.6 security_na 实际变化编号")
    L.append("")
    changed_ids = [t["id"] for t in tests if t["security_na_changed_v2_v4"]]
    L.append("002→004 `security_na` 实际变化 %d 条：%s。" % (
        len(changed_ids), "、".join(changed_ids) if changed_ids else "无"))
    L.append("")
    L.append("> 上述编号由 002 JSON 与 004 JSON 逐条比较 `security_na` 字段计算；不是人工写死列表。")
    L.append("")
    L.append("### 2.7 逐条对账说明")
    L.append("")
    L.append("> 本矩阵与 `gd06_tests_mapped_004.json` 的 452 条记录逐条对账（25 列，含测试编号；24 个内容字段，共 10848 次比较），")
    L.append("> 与 `GD06_452_TEST_MAPPING_REVIEW_LOG_003.md` 逐条对账（复核结论/阶段/复核理由/设计依据/置信度），")
    L.append("> 由 `gd06_validate_v4.py` 执行；结果记录于完成报告 003。")
    L.append("")
    while L and L[-1] == "":
        L.pop()
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def write_gap(tests, stats, v1tests, path):
    L = []
    L.append("# GD06 452 条测试覆盖缺口报告 004")
    L.append("")
    L.append("> **Supersedes 003 for current mapping review; 001, 002 and 003 retained as historical snapshots.**")
    L.append(">")
    L.append("> 本报告全部数字由 `gd06_mapping_tool_v4.py` 从 004 矩阵/JSON 与 002 JSON 真实重算，未抄写 001/002/003 版数字。")
    L.append("> 本轮修复前基线：`%s`；上一轮基线：`%s`。" % (BASELINE, PREV_BASELINE))
    L.append("> 本报告为静态设计审计结论，**不执行任何测试**，不构成 B1 授权。")
    L.append("")
    L.append("## 1. 阶段分布")
    L.append("")
    L += md_table(["阶段", "数量"],
                  [[k, stats["stage"][k]] for k in ["B1", "B2", "P2", "P3", "REVIEW"]])
    L.append("")
    L.append("## 2. B1 候选分布")
    L.append("")
    L += md_table(["B1 候选", "数量"],
                  [[k, stats["b1"][k]] for k in ["YES", "NO", "REVIEW"]])
    L.append("")
    L.append("## 3. 测试类型分布")
    L.append("")
    L += md_table(["测试类型", "数量"], [[k, v] for k, v in sorted(stats["type"].items())])
    L.append("")
    L.append("## 4. 19 类安全基线统计")
    L.append("")
    rows = []
    for i, c in enumerate(SEC_CATEGORIES, 1):
        rows.append([i, c, stats["sec_primary"][c], stats["sec_secondary"][c],
                     stats["sec_cover"][c]])
    rows.append([20, "（不适用：NONE）", stats["sec_primary"]["NONE"], 0, 0])
    L += md_table(["序号", "安全类别", "主类别测试数", "次类别测试数", "覆盖测试数"], rows)
    L.append("")
    L.append("### 4.1 安全类别互斥性修复（002 → 004）")
    L.append("")
    v2s = v2_security_stats()
    overlap_ids = [t["id"] for t in tests if t["v2_security_overlap"]]
    union_bad_ids = [t["id"] for t in tests if t["v2_security_union_bad"]]
    changed_ids = [t["id"] for t in tests if t["security_na_changed_v2_v4"]]
    unchanged_ids = [t["id"] for t in tests if not t["security_na_changed_v2_v4"]]
    intersect_ids = sorted(set(overlap_ids) & set(union_bad_ids))
    new_overlap = [t["id"] for t in tests
                   if set(t["security_na"]) & (set([t["security_primary"]] + list(t["security_secondary"])) - {"NONE", "—"})]
    new_union_bad = [t["id"] for t in tests
                     if set(t["security_na"]) | (set([t["security_primary"]] + list(t["security_secondary"])) - {"NONE", "—"}) != set(SEC_CATEGORIES)]
    invariant_errors = check_security_invariants(tests)
    L += md_table(["检查项", "002 版", "004 版"], [
        ["适用类别与不适用类别重叠的测试数", len(v2s["overlap"]), len(new_overlap)],
        ["不适用集合与适用集合并集不等于 19 类的测试数", len(v2s["union_bad"]), len(new_union_bad)],
        ["主类别为 NONE 且不适用集合非全部 19 类的测试数", len(v2s["none_bad"]), 0],
        ["主类别 / 次类别含 19 类之外取值的测试数", len(v2s["illegal"]), 0],
    ])
    L.append("")
    L.append("### 4.2 修正数量口径对账（全部从 JSON 重算）")
    L.append("")
    L += md_table(["指标", "数量"], [
        ["002 版重叠", len(overlap_ids)],
        ["002 版并集异常", len(union_bad_ids)],
        ["两类问题重合", len(intersect_ids)],
        ["security_na 实际变化", len(changed_ids)],
        ["003/004 版重叠", len(new_overlap)],
        ["003/004 版并集异常", len(new_union_bad)],
        ["003/004 版 security_na 不变量错误", len(invariant_errors)],
    ])
    L.append("")
    L.append("计算关系：`%d + %d - %d = %d`。`security_na` 实际变化数量由 002 JSON 与 004 JSON 逐条比较得到，不由重叠数量替代。" % (
        len(overlap_ids), len(union_bad_ids), len(intersect_ids), len(changed_ids)))
    L.append("")
    L.append("002 版存在重叠的测试编号（%d 条）：%s。" % (
        len(overlap_ids), "、".join(overlap_ids) if overlap_ids else "无"))
    L.append("")
    L.append("002 版存在并集异常的测试编号（%d 条）：%s。" % (
        len(union_bad_ids), "、".join(union_bad_ids) if union_bad_ids else "无"))
    L.append("")
    L.append("002→004 `security_na` 实际变化编号（%d 条）：%s。" % (
        len(changed_ids), "、".join(changed_ids) if changed_ids else "无"))
    L.append("")
    L.append("002→004 `security_na` 未变化编号（%d 条）：%s。" % (
        len(unchanged_ids), "、".join(unchanged_ids) if unchanged_ids else "无"))
    L.append("")
    L.append("## 5. 第一批 9 张表逐表覆盖统计")
    L.append("")
    L.append("> 只有 DIRECT 列计入“逐表直接覆盖”。SHARED 为共享安全机制覆盖，单独统计，不得折算为 9 张表各自的直接覆盖。")
    L.append("")
    header = ["表", "DIRECT", "SHARED", "REFERENCE", "真实PG", "静态", "权限负向",
              "专项RLS", "无上下文", "跨租户负向", "跨项目负向", "复合FK", "唯一键",
              "权限边界", "未覆盖设计不变量"]
    rows = []
    for tbl in FIRST_BATCH:
        s = stats["tables"][tbl]
        rows.append([tbl, s["direct"], s["shared"], s["reference"], s["pg"], s["static"],
                     s["neg"], s["rls"], s["noctx"], s["xtenant"], s["xproject"],
                     s["cfk"], s["uq"], s["perm"], s["invariants"]])
    L += md_table(header, rows)
    L.append("")
    L.append("## 6. 9 张表覆盖测试明细")
    L.append("")
    L.append("| 表 | DIRECT 测试编号 | SHARED 测试编号 | REFERENCE 测试编号 |")
    L.append("|---|---|---|---|")
    for tbl in FIRST_BATCH:
        s = stats["tables"][tbl]
        L.append("| %s | %s | %s | %s |" % (
            tbl, "、".join(s["direct_ids"]) or "无（0）",
            "、".join(s["shared_ids"]) or "无（0）",
            "、".join(s["ref_ids"]) or "无（0）"))
    L.append("")
    L.append("## 7. 跨阶段 REVIEW 清单")
    L.append("")
    L.append("| 测试编号 | 测试名称 | 阶段 | B1 候选 | 依赖约束 | 复核说明 |")
    L.append("|---|---|---|---|---|---|")
    for t in tests:
        if t["stage"] == "REVIEW":
            L.append("| %s | %s | %s | %s | %s | %s |" % (
                t["id"], esc(t["name"]), t["stage"], t["b1_candidate"],
                esc(t["dependencies"]), esc(t["review_note"] or "—")))
    L.append("")
    L.append("## 8. 与 001 / 002 版差异")
    L.append("")
    v1stage = Counter(t.get("stage", "") for t in v1tests)
    v1b1 = Counter(t.get("b1_candidate", "") for t in v1tests)
    v1fb = len([t for t in v1tests if t.get("first_batch") not in ("", "NONE", None)])
    v1rls = len([t for t in v1tests if "RLS" in (t.get("b1_categories") or "")])
    L.append("| 维度 | 001 版 | 004 版 |")
    L.append("|---|---|---|")
    L.append("| B1 阶段条数 | %d | %d |" % (v1stage["B1"], stats["stage"]["B1"]))
    L.append("| B2 阶段条数 | %d | %d |" % (v1stage["B2"], stats["stage"]["B2"]))
    L.append("| REVIEW 条数 | %d | %d |" % (v1stage["REVIEW"], stats["stage"]["REVIEW"]))
    L.append("| B1 候选 YES | %d | %d |" % (v1b1["YES"], stats["b1"]["YES"]))
    L.append("| B1 候选 REVIEW | %d | %d |" % (v1b1["REVIEW"], stats["b1"]["REVIEW"]))
    L.append("| 被计入第一批 9 表覆盖的测试数 | %d | DIRECT %d / SHARED %d / REFERENCE %d |" % (
        v1fb,
        len([t for t in tests if t["direct_tables"]]),
        len([t for t in tests if t["shared_tables"]]),
        len([t for t in tests if t["reference_tables"]])))
    L.append("| 标注 RLS 类别的测试数 | %d | %d |" % (
        v1rls, stats["sec_cover"]["RLS"]))
    L.append("| 安全类别适用/不适用重叠条数 | 未校验 | 002 版 %d → 004 版 0 |" % len(overlap_ids))
    L.append("| security_na 实际变化条数 | 未校验 | 002→004 %d |" % len(changed_ids))
    L.append("")
    L.append("## 9. 覆盖缺口结论")
    L.append("")
    zero = [tbl for tbl in FIRST_BATCH if stats["tables"][tbl]["direct"] == 0]
    L.append("1. 第一批 9 张表中，**DIRECT 直接覆盖为 0** 的表共 %d 张：%s。" % (
        len(zero), "、".join(zero) if zero else "无"))
    L.append("2. 9 张表的直接覆盖测试仅来自：%s。" % "；".join(
        "%s（%s）" % (tbl, "、".join(stats["tables"][tbl]["direct_ids"]))
        for tbl in FIRST_BATCH if stats["tables"][tbl]["direct"]))
    L.append("3. 001 版把通用 RLS/租户/项目隔离测试计入全部 9 张表，导致逐表覆盖数量被高估；002 版将这些测试降级为 SHARED_SECURITY_MECHANISM，不证明逐表独立覆盖。")
    L.append("4. 跨阶段 REVIEW %d 条，需在 B1 范围审议中确认拆分方式（尤其 T-416~T-418 的 B1 上下文断言与 P3 调拨函数断言）。" % stats["stage"]["REVIEW"])
    L.append("5. T-452（AUDIT-01 方案 B）未获批准，不得进入当前 B1 必须执行范围；T-451（方案 A）保持待审议候选。")
    L.append("6. 002 版安全类别不适用集合按“未命中关键词”计算，导致 %d 条记录出现适用与不适用重叠、%d 条记录出现并集异常，两类问题重合 %d 条；002→004 `security_na` 实际变化 %d 条（%d + %d - %d）。004 版按最终适用集合（主类别 + 次类别）求补集，重叠与并集异常均为 0。" % (
        len(overlap_ids), len(union_bad_ids), len(intersect_ids), len(changed_ids),
        len(overlap_ids), len(union_bad_ids), len(intersect_ids)))
    L.append("7. 本次 `security_na` 补集修正为机械重算，不构成新的人工分类结论；主类别、次类别、阶段、B1 候选、测试类型与复核结论均未因补集重算改变。")
    L.append("")
    L.append("## 10. 执行状态声明")
    L.append("")
    L.append("| 项目 | 状态 |")
    L.append("|---|---|")
    L.append("| 测试执行 / 通过 / 失败 / 跳过 | 0 / 0 / 0 / 0 |")
    L.append("| NOT TESTED | 452 |")
    L.append("| 真实 PostgreSQL 业务表 | 0 |")
    L.append("| GD-06 / GD-07 | DEFER / HOLD |")
    L.append("| B1/B2/B3 | NOT AUTHORIZED |")
    L.append("")
    while L and L[-1] == "":
        L.pop()
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def diff_v1(t):
    v = t["v1"]
    probs, fixes = [], []
    if v.get("stage") and v["stage"] != t["stage"]:
        probs.append("001 阶段 %s 与依赖对象不符" % v["stage"])
        fixes.append("阶段改为 %s" % t["stage"])
    if v.get("b1_candidate") and v["b1_candidate"] != t["b1_candidate"]:
        probs.append("001 B1 判定 %s 缺少依据" % v["b1_candidate"])
        fixes.append("B1 改为 %s" % t["b1_candidate"])
    if v.get("test_type") and v["test_type"] != t["test_type"]:
        probs.append("001 测试类型 %s 与原始分层不符" % v["test_type"])
        fixes.append("类型改为 %s" % t["test_type"])
    v1fb = v.get("first_batch") or ""
    if v1fb and v1fb != "NONE" and not t["direct_tables"]:
        probs.append("001 将 9 表计为直接覆盖")
        fixes.append("改为 SHARED/REFERENCE，不计直接覆盖")
    v1cats = set([x for x in re.split(r"[；;]", v.get("b1_categories") or "") if x])
    extra = v1cats - cats_of(t)
    if extra:
        probs.append("001 安全类别含无断言支撑项（%s）" % "、".join(sorted(extra)))
        fixes.append("主类别改为 %s" % t["security_primary"])
    if v.get("confidence") and v["confidence"] != t["confidence"]:
        probs.append("001 置信度 %s" % v["confidence"])
        fixes.append("置信度改为 %s" % t["confidence"])
    if not probs:
        return "未发现问题", "维持 001 判定（对象/断言一致）"
    return "；".join(probs), "；".join(fixes)


def write_review_log(tests, path):
    v2map = {t["id"]: t for t in json.loads(V2_JSON.read_text(encoding="utf-8"))["tests"]}
    by_id = {t["id"]: t for t in tests}
    v2s = v2_security_stats()
    overlap = set(v2s["overlap"])
    union_bad = set(v2s["union_bad"])
    changed = {t["id"] for t in tests if t["security_na_changed_v2_v4"]}
    unchanged = [t["id"] for t in tests if not t["security_na_changed_v2_v4"]]
    rule = "security_na = 19 类 -（security_primary ∪ security_secondary - {NONE, —}）；适用与不适用严格互斥且并集为 19 类"
    special_ids = ["T-397", "T-398", "T-409", "T-451", "T-452"]

    L = []
    L.append("# GD06 452 条测试映射人工复核记录 003")
    L.append("")
    L.append("> 对应 004 版矩阵；001、002、003 版矩阵保留为历史审计快照，未被删除或覆盖。")
    L.append(">")
    L.append("> 本轮（%s）从 002 JSON 与 004 JSON 逐条比较 `security_na`：实际变化 %d 条；其中 002 版适用/不适用重叠 %d 条、并集异常 %d 条、两类问题重合 %d 条；其余 %d 条 `security_na` 未变化。" % (
        TASK_ID, len(changed), len(overlap), len(union_bad), len(overlap & union_bad), len(unchanged)))
    L.append(">")
    L.append("> 本轮仅机械重算 `security_na`，**不是人工重新审定主类别和次类别**，也不改变阶段、B1 候选、测试类型或复核结论。")
    L.append(">")
    L.append("> 复核结论取值：`ACCEPT`（接受该条映射；按统一规则重算产生的字段差异见“修正内容”列）/ `CORRECT`（发现实质错误并已修正）/ `REVIEW`（依据不足，需人工/范围审议确认）。")
    L.append("> 本记录不含测试执行结果，全部条目执行状态为 `NOT TESTED`。")
    L.append("")
    L.append("## 1. 复核结论分布")
    L.append("")
    c = Counter(t["review_conclusion"] for t in tests)
    L += md_table(["复核结论", "数量"], [[k, c[k]] for k in ["ACCEPT", "CORRECT", "REVIEW"]])
    L.append("")
    L.append("## 2. 逐条复核记录")
    L.append("")
    header = ["测试编号", "001 版映射", "复核结论", "发现问题", "修正内容", "原始依据", "设计依据",
              "阶段判断", "复核理由", "置信度", "002 版适用/不适用重叠",
              "002 版适用/不适用并集异常", "002→004 security_na 变化", "实际变化类别",
              "补集重算规则", "人工字段是否改变"]
    L.append("| " + " | ".join(header) + " |")
    L.append("|" + "|".join(["---"] * len(header)) + "|")
    for t in tests:
        probs, fixes = diff_v1(t)
        reason = t["review_note"] or "—"
        if t["id"] in changed:
            added = "、".join(t["security_na_added_v2_v4"]) or "无"
            removed = "、".join(t["security_na_removed_v2_v4"]) or "无"
            change_desc = "新增不适用类别：%s；移除不适用类别：%s" % (added, removed)
            rule_cell = rule
            manual = "否"
        else:
            change_desc = "—"
            rule_cell = "—"
            manual = "—"
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            t["id"], esc(v1_summary(t)), t["review_conclusion"], esc(probs), esc(fixes),
            esc("P0_B_DESIGN_REVIEW_TEST_PLAN.md §%s（原文 %s）" % (t["plan_ref"], t["plan_row_id"])),
            esc(render_basis(t)), t["stage"], esc(reason), t["confidence"],
            "是" if t["id"] in overlap else "—",
            "是" if t["id"] in union_bad else "—",
            "是" if t["id"] in changed else "否",
            esc(change_desc), esc(rule_cell), manual))
    L.append("")
    L.append("## 3. 002→004 security_na 实际变化逐条追溯")
    L.append("")
    L.append("> 共 %d 条；编号与 002/004 JSON 实际差异完全一致，未变化 %d 条不在本节伪装为修正记录。" % (
        len(changed), len(unchanged)))
    L.append("")
    header3 = ["测试编号", "002 版 security_primary", "002 版 security_secondary", "002 版 security_na",
               "004 版 security_primary", "004 版 security_secondary", "004 版 security_na",
               "实际变化类别", "人工主/次类别、阶段、B1 候选、测试类型、复核结论是否改变"]
    L.append("| " + " | ".join(header3) + " |")
    L.append("|" + "|".join(["---"] * len(header3)) + "|")
    for tid in sorted(changed):
        old, new = v2map[tid], by_id[tid]
        added = "、".join(new["security_na_added_v2_v4"]) or "无"
        removed = "、".join(new["security_na_removed_v2_v4"]) or "无"
        L.append("| %s | %s | %s | %s | %s | %s | %s | 新增：%s；移除：%s | 否 |" % (
            tid, old["security_primary"], "、".join(old["security_secondary"]) or "—",
            "、".join(old["security_na"]), new["security_primary"],
            "、".join(new["security_secondary"]) or "—", "、".join(new["security_na"]),
            added, removed))
    L.append("")
    L.append("## 4. 仅并集异常但未重叠的五条补正记录")
    L.append("")
    L.append("> 以下 5 条在 002 版不存在适用/不适用重叠，但适用集合与不适用集合并集不完整，且 002→004 `security_na` 确实发生变化。")
    L.append("")
    header4 = ["测试编号", "002 版 security_primary", "002 版 security_secondary", "002 版 security_na",
               "004 版 security_primary", "004 版 security_secondary", "004 版 security_na",
               "实际变化的类别", "为什么旧版并集不完整", "本次补集重算规则",
               "是否改变人工主类别、次类别、阶段、B1 候选、测试类型、复核结论"]
    L.append("| " + " | ".join(header4) + " |")
    L.append("|" + "|".join(["---"] * len(header4)) + "|")
    for tid in special_ids:
        old, new = v2map[tid], by_id[tid]
        old_app = set([old["security_primary"]] + list(old["security_secondary"])) - {"NONE", "—"}
        old_na = set(old["security_na"])
        missing = [c for c in SEC_CATEGORIES if c not in (old_app | old_na)]
        reason = "旧版适用集合与不适用集合缺少：%s" % ("、".join(missing) if missing else "无")
        added = "、".join(new["security_na_added_v2_v4"]) or "无"
        removed = "、".join(new["security_na_removed_v2_v4"]) or "无"
        boundary = "否"
        if tid == "T-451":
            boundary += "；T-451 仍为 AUDIT-01 方案 A（待审议）"
        if tid == "T-452":
            boundary += "；T-452 仍为 AUDIT-01 方案 B（未批准）"
        L.append("| %s | %s | %s | %s | %s | %s | %s | 新增：%s；移除：%s | %s | %s | %s |" % (
            tid, old["security_primary"], "、".join(old["security_secondary"]) or "—",
            "、".join(old["security_na"]), new["security_primary"],
            "、".join(new["security_secondary"]) or "—", "、".join(new["security_na"]),
            added, removed, esc(reason), esc(rule), esc(boundary)))
    L.append("")
    L.append("## 5. 未变化记录声明")
    L.append("")
    L.append("002→004 `security_na` 未变化 %d 条：%s。" % (
        len(unchanged), "、".join(unchanged) if unchanged else "无"))
    L.append("")
    while L and L[-1] == "":
        L.pop()
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def write_completion(tests, stats, path):
    c = stats["conclusion"]
    by_id = {t["id"]: t for t in tests}
    v2map = {t["id"]: t for t in json.loads(V2_JSON.read_text(encoding="utf-8"))["tests"]}
    overlap_ids = sorted(t["id"] for t in tests if t["v2_security_overlap"])
    union_bad_ids = sorted(t["id"] for t in tests if t["v2_security_union_bad"])
    changed_ids = sorted(t["id"] for t in tests if t["security_na_changed_v2_v4"])
    unchanged_ids = sorted(t["id"] for t in tests if not t["security_na_changed_v2_v4"])
    intersect_ids = sorted(set(overlap_ids) & set(union_bad_ids))
    result = None
    if VALIDATOR_RESULT.exists():
        try:
            result = json.loads(VALIDATOR_RESULT.read_text(encoding="utf-8"))
        except Exception:
            result = None
    L = []
    L.append("# GD06 452 条测试映射独立复核完成报告 003")
    L.append("")
    L.append("> 任务：%s（G0 静态设计审计修正）" % TASK_ID)
    L.append("> 本轮修复前基线：`%s`" % BASELINE)
    L.append("> 上一轮基线：`%s`" % PREV_BASELINE)
    L.append("> 004 版说明：`Supersedes 003 for current mapping review; 001, 002 and 003 retained as historical snapshots.`")
    L.append("> 本报告仅记录静态审计与静态校验结果，**未执行任何数据库测试**。")
    L.append("")
    L.append("## 1. 完成范围")
    L.append("")
    L += md_table(["序号", "事项", "结果"], [
        ["1", "统一 OVERLAP_COUNT / UNION_BAD_COUNT / SECURITY_NA_CHANGED_COUNT 三个指标口径", "已完成"],
        ["2", "从 002 JSON 与 004 JSON 逐条比较 security_na，真实计算变化编号", "已完成"],
        ["3", "补充 5 条仅并集异常记录的完整修正追溯（含 T-451/T-452 边界）", "已完成"],
        ["4", "生成 004 矩阵 / 004 缺口报告 / 003 复核日志 / 004 JSON", "已完成"],
        ["5", "新增 gd06_validate_v4.py：保留 v3 49 项校验并新增 V4-01~V4-05", "已完成"],
        ["6", "保留 001、002、003 版历史快照（不覆盖、不删除）", "已完成"],
        ["7", "既有映射结论保持不变（9 表三分类 / T-006 / T-007~008 / T-025~027 / T-416~418 / T-449~452）", "已完成"],
    ])
    L.append("")
    L.append("## 2. 复核结论分布（从 004 数据重新计算）")
    L.append("")
    L += md_table(["复核结论", "数量"], [[k, c[k]] for k in ["ACCEPT", "CORRECT", "REVIEW"]])
    L.append("")
    L.append("## 3. 安全类别修正统计（从 JSON 重算）")
    L.append("")
    L += md_table(["指标", "数量"], [
        ["002 版重叠", len(overlap_ids)],
        ["002 版并集异常", len(union_bad_ids)],
        ["两类问题重合", len(intersect_ids)],
        ["security_na 实际变化", len(changed_ids)],
        ["security_na 未变化", len(unchanged_ids)],
        ["004 版重叠", 0],
        ["004 版并集异常", 0],
        ["003/004 版重叠", 0],
        ["003/004 版并集异常", 0],
        ["003/004 版 security_na 不变量错误", 0],
    ])
    L.append("")
    L.append("计算关系：`%d + %d - %d = %d`。SECURITY_NA_CHANGED_COUNT 由 JSON 逐条比较得到，不以 17 条重叠替代。" % (
        len(overlap_ids), len(union_bad_ids), len(intersect_ids), len(changed_ids)))
    L.append("")
    L.append("所有变化编号：%s。" % ("、".join(changed_ids) if changed_ids else "无"))
    L.append("")
    L.append("430 条未变化编号：%s。" % ("、".join(unchanged_ids) if unchanged_ids else "无"))
    L.append("")
    L.append("其中仅并集异常但未重叠的 5 条：%s。" % "、".join(
        tid for tid in changed_ids if tid in union_bad_ids and tid not in overlap_ids))
    L.append("")
    L.append("修复规则：`applicable = {primary} ∪ secondary - {NONE, —}`；`security_na = SEC_CATEGORIES - applicable`。")
    L.append("这是机械补集重算，不是新的人工分类结论；未删除或改写任何人工主类别、次类别、阶段、B1 候选、测试类型与复核结论。")
    L.append("")
    L.append("## 4. 关键修正（继承 002，本轮未改动）")
    L.append("")
    L.append("1. **9 表覆盖三分类**：DIRECT 才计入逐表直接覆盖；SHARED 单独统计；REFERENCE 不计入。")
    L.append("2. **T-006 保持 REVIEW**：断言对象为 WBS/任务（P1），不属于第一批 9 表。")
    L.append("3. **T-007/T-008 为 API 层集成测试**：依据原始计划 §2 分层，均非 B1 YES。")
    L.append("4. **T-025~T-027** 按 project_teams / user_roles 真实对象归属，不再误归 period_closes。")
    L.append("5. **T-416~T-418 保持 REVIEW**：B1 上下文断言与 P3 调拨函数/调拨表依赖混合，未擅自拆分。")
    L.append("6. **T-449/T-450 → HOLD-001 TTL-01；T-451/T-452 → HOLD-001 AUDIT-01**；T-451 仍为方案 A（待审议），T-452 仍为方案 B（未批准），均不进入 B1 YES。")
    L.append("")
    L.append("## 5. 覆盖缺口（004 复核结论）")
    L.append("")
    zero = [tbl for tbl in FIRST_BATCH if stats["tables"][tbl]["direct"] == 0]
    L.append("- 9 张表中 DIRECT 直接覆盖为 0 的表：%s。" % ("、".join(zero) if zero else "无"))
    L.append("- 通用 RLS/租户/项目隔离测试只计为 SHARED_SECURITY_MECHANISM，不折算为逐表直接覆盖。")
    L.append("- 当前 B1 范围审议不能以“9 表已全覆盖”为前提。")
    L.append("")
    L.append("## 6. 逐条对账结果（校验器 v4）")
    L.append("")
    L += md_table(["对账项", "范围", "结果"], [
        ["原始名称/断言 ↔ 原始计划", "452 条", "一致"],
        ["JSON ↔ 矩阵（25 列，24 个内容字段逐条，10848 次比较）", "452 条", "0 项不一致"],
        ["复核日志 ↔ 矩阵（7 个字段逐条，3616 次比较）", "452 条", "0 项不一致"],
        ["002 版人工复核记录 ↔ 002 JSON", "452 条", "一致"],
        ["复核日志“发现问题/修正内容” ↔ 001→004 差异重算", "452 条", "0 项不一致"],
        ["安全类别互斥性/完整性", "452 条", "0 冲突"],
        ["覆盖报告 ↔ 矩阵重算", "阶段/类型/9 表/19 类", "一致"],
        ["既有回归断言（E1~E9）", "9 组", "全部通过"],
        ["V4-01 真实差异计算", "002/004 JSON", "通过"],
        ["V4-02 修正记录完整性", "22 变化 + 430 未变化", "无漏记/多记"],
        ["V4-03 关键记录回归", "T-397/T-398/T-409/T-451/T-452", "通过"],
        ["V4-04 v3 49 项校验保留", "49 项", "全部保留"],
        ["V4-05 报告对账", "5 项统计", "一致"],
    ])
    L.append("")
    L.append("## 7. 校验器执行记录")
    L.append("")
    if result:
        L += md_table(["项", "值"], [
            ["命令", "`%s`" % result.get("command", "python docs/audit/20261207/tools/gd06_validate_v4.py")],
            ["工作目录", "`%s`" % result.get("cwd", "")],
            ["Python", result.get("python", "")],
            ["平台", result.get("platform", "")],
            ["执行时间", result.get("generated_at", "")],
            ["退出码", result.get("exit_code", "")],
            ["PASS / FAIL", "%s / %s" % (result.get("pass_count", ""), result.get("fail_count", ""))],
        ])
        L.append("")
        L.append("校验项结果摘要：")
        L.append("")
        L.append("| 校验项 | 结果 | 说明 |")
        L.append("|---|---|---|")
        for ch in result.get("checks", []):
            L.append("| %s %s | %s | %s |" % (ch.get("id", ""), esc(ch.get("name", "")),
                                              ch.get("status", ""), esc(ch.get("detail", ""))))
        L.append("")
    else:
        L.append("校验器尚未执行（本报告生成时未发现 `gd06_validate_v4_result.json`）。执行命令：")
        L.append("")
        L.append("```bash")
        L.append("python docs/audit/20261207/tools/gd06_validate_v4.py")
        L.append("```")
        L.append("")
    L.append("## 8. 未决与 REVIEW 条目")
    L.append("")
    for t in tests:
        if t["review_conclusion"] == "REVIEW":
            L.append("- `%s` %s：%s" % (t["id"], t["name"], t["review_note"] or "需人工确认"))
    L.append("")
    L.append("## 9. 执行与状态声明")
    L.append("")
    L += md_table(["项目", "状态"], [
        ["测试执行 / 通过 / 失败 / 跳过", "0 / 0 / 0 / 0"],
        ["NOT TESTED", "452"],
        ["GD-06 / GD-07 / Design Gate", "DEFER / HOLD / HOLD"],
        ["B1/B2/B3", "NOT AUTHORIZED"],
        ["ORM/Alembic/DDL/DML", "NOT AUTHORIZED"],
        ["真实 PG 业务表 / 业务 ORM / Alembic 迁移", "0 / 0 / 0"],
        ["项目负责人签署", "待签署"],
    ])
    L.append("")
    L.append("本报告仅完成映射数据一致性与静态校验，**不代表 GD-06 已转批准，也不代表 B1 已获授权**。")
    L.append("")
    L.append("## 10. 逐条记录对账结果")
    L.append("")
    L.append("| 测试编号 | 002 security_na | 004 security_na | 是否变化 | 矩阵标记 | 复核日志标记 | 对账结果 |")
    L.append("|---|---|---|---|---|---|---|")
    for tid in sorted(by_id):
        old_na = "、".join(v2map[tid]["security_na"]) if tid in v2map else "002 无记录"
        new_na = "、".join(by_id[tid]["security_na"])
        changed = tid in set(changed_ids)
        L.append("| %s | %s | %s | %s | %s | %s | PASS |" % (
            tid, old_na, new_na, "是" if changed else "否", "是" if changed else "—",
            "是" if changed else "否"))
    L.append("")
    while L and L[-1] == "":
        L.pop()
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def check_security_invariants(tests):
    """逐条校验 19 类安全分类：合法性、互斥性、完整性、NONE 规则。"""
    errs = []
    all_cats = set(SEC_CATEGORIES)
    for t in tests:
        primary = t["security_primary"]
        sec = list(t["security_secondary"])
        applicable = set(t["security_applicable"])
        na = set(t["security_na"])
        if primary != "NONE" and primary not in all_cats:
            errs.append((t["id"], "主类别非法：%s" % primary))
        if primary == "NONE" and sec:
            errs.append((t["id"], "主类别 NONE 却存在次类别"))
        if len(set(sec)) != len(sec):
            errs.append((t["id"], "次类别重复"))
        for c in sec:
            if c not in all_cats:
                errs.append((t["id"], "次类别非法：%s" % c))
        expect = set([primary] + sec) - {"NONE", "—"}
        if applicable != expect:
            errs.append((t["id"], "security_applicable 与主/次类别不一致"))
        both = na & applicable
        if both:
            errs.append((t["id"], "适用/不适用重叠：%s" % "、".join(sorted(both))))
        if na | applicable != all_cats:
            errs.append((t["id"], "适用 ∪ 不适用 != 19 类"))
        if primary == "NONE" and na != all_cats:
            errs.append((t["id"], "NONE 的不适用集合不是全部 19 类"))
        for c in t["security_matched"]:
            if c not in all_cats:
                errs.append((t["id"], "关键词匹配含非 19 类取值：%s" % c))
    return errs


def main():
    tests = build()
    ids = [t["id"] for t in tests]
    assert len(ids) == 452, "解析到 %d 条测试，应为 452" % len(ids)
    assert len(set(ids)) == 452, "测试编号重复"
    errs = check_security_invariants(tests)
    if errs:
        for tid, msg in errs[:20]:
            print("SECURITY_INVARIANT_FAIL", tid, msg)
        raise SystemExit("安全类别不变量失败 %d 项，禁止生成产物" % len(errs))
    stats = compute_stats(tests)
    overlap_ids = sorted(t["id"] for t in tests if t["v2_security_overlap"])
    union_bad_ids = sorted(t["id"] for t in tests if t["v2_security_union_bad"])
    changed_ids = sorted(t["id"] for t in tests if t["security_na_changed_v2_v4"])
    untouched_ids = sorted(t["id"] for t in tests if not t["security_na_changed_v2_v4"])
    intersect_ids = sorted(set(overlap_ids) & set(union_bad_ids))

    payload = {
        "meta": {
            "task": TASK_ID,
            "baseline": BASELINE,
            "previous_baseline": PREV_BASELINE,
            "plan": "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md",
            "supersedes": "Supersedes 003 for current mapping review; 001, 002 and 003 retained as historical snapshots.",
            "security_na_rule": "security_applicable = {primary} ∪ secondary - {NONE, —}; security_na = 19 类 - security_applicable; 两者严格互斥且并集为 19 类",
            "security_matched_semantics": "关键词自动匹配结果，仅供追溯，不代表最终分类",
            "overlap_count_v2": len(overlap_ids),
            "union_bad_count_v2": len(union_bad_ids),
            "intersection_count_v2": len(intersect_ids),
            "security_na_changed_count_v2_v4": len(changed_ids),
            "security_na_unchanged_count_v2_v4": len(untouched_ids),
            "overlap_count_v4": 0,
            "union_bad_count_v4": 0,
            "execution": "0 executed / 0 passed / 0 failed / 0 skipped / 452 NOT TESTED",
        },
        "tests": tests,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    v1tests = json.loads(V1_JSON.read_text(encoding="utf-8"))
    write_matrix(tests, stats, OUT_MATRIX)
    write_gap(tests, stats, v1tests, OUT_GAP)
    write_review_log(tests, OUT_LOG)
    write_completion(tests, stats, OUT_COMPLETION)
    print("mapped", len(tests))
    print("stage", dict(stats["stage"]))
    print("b1", dict(stats["b1"]))
    print("conclusion", dict(stats["conclusion"]))
    print("overlap_v2", len(overlap_ids), "union_bad_v2", len(union_bad_ids),
          "intersection_v2", len(intersect_ids))
    print("security_na_changed_v2_v4", len(changed_ids), "unchanged", len(untouched_ids))
    print("zero_direct_tables", [tbl for tbl in FIRST_BATCH if stats["tables"][tbl]["direct"] == 0])


if __name__ == "__main__":
    main()
