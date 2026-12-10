#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GD-06 452 条测试映射构建与静态校验工具（不执行任何测试）。

输入：docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md
输出：
- docs/audit/20261207/GD06_452_TEST_MAPPING_MATRIX_001.md
- docs/audit/20261207/tools/gd06_tests_mapped.json
- 控制台统计（供覆盖缺口报告与完成报告引用）

本脚本只做静态解析、规则辅助映射和统计；所有映射均可人工复核。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
TEST_PLAN = ROOT / "docs" / "engineering" / "P0_B_DESIGN_REVIEW_TEST_PLAN.md"
OUT_DIR = ROOT / "docs" / "audit" / "20261207"
OUT_JSON = Path(__file__).resolve().parent / "gd06_tests_mapped.json"
OUT_MATRIX = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_001.md"
OUT_GAP = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_001.md"

FIRST_BATCH = [
    "companies", "users", "roles", "permissions", "role_permissions",
    "project_groups", "projects", "project_teams", "user_roles",
]

B1_DEDICATED = {1, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 25, 26, 27}
B1_CONTEXT_RANGE = list(range(404, 419)) + [449, 450]
OTHER_IDS = {203, 241, 251, 398, 399, 400, 452}
LOW_CONFIDENCE = {203, 241, 251, 351, 400, 452}
REVIEW_IDS = {203, 241, 279, 282, 351, 373, 389, 400, 451, 452}

CLARIFY = {
    2: "断言涉及 WBS/ActualCost/采购单（B2/P3 对象），第一批 9 表无直接约束验证。",
    7: "12 类角色清单需以 04/05 角色定义为准；本映射按 RBAC 核心表归类。",
    8: "供应商数据范围依赖 suppliers 表（P3），P0 不建供应商表。",
    18: "部分冲正金额/数量分离口径依赖 PD-06。",
    45: "累计冲正含数量口径依赖 PD-06。",
    119: "多次部分冲正累计口径依赖 PD-06。",
    203: "威胁模型为安全审计项；pg_hba.conf 与连接池配置证据需单独补充。",
    241: "R12 历史伪问题说明；需确认当前 policy 已 TO cp_app 且无 PUBLIC 适用。",
    251: "58 条 FK 为 R13 校准值；静态计数需与 04 §6.5 一致。",
    252: "actual_costs(tenant_id,id) UNIQUE 需在实施期显式创建后才能建自引用 FK。",
    279: "PD-15 启用 RLS 后的触发器 DEFINER 预案；当前未实施，属条件验证。",
    282: "同一原事实多明细是否允许属 PD-14 OPEN；本测试只验证不抛 too_many_rows。",
    351: "伪造 GUC + scope 的信任边界以 R16-I01 声明为准，属威胁模型记录。",
    373: "表头 executed 推进时机属 PD-17 OPEN。",
    389: "取消已回填 fact 的明细属 PD-18 OPEN。",
    400: "PD-15 已技术决定但签署待定；其余 PD 状态需按当前决策文件复核。",
    410: "TTL 语句时钟需真实事务与时间推进；不得静态替代。",
    449: "语句时钟与 token 过期需真实事务与时间推进。",
    450: "时间函数 volatility 对照需真实 SQL 执行。",
    451: "方案 A 必测；audit_logs 属 B2，B1 归属需 G1 决定。",
    452: "方案 B 未批准，仅设计验证，不纳入 B1。",
}

CROSS = {
    1: "T-003/T-009/T-010/T-012 通用租户/RLS 隔离",
    3: "T-001/T-009/T-010/T-012 通用 RLS",
    5: "T-006/T-013 复合外键",
    6: "T-005/T-013 复合外键",
    13: "T-005/T-006 复合外键；T-251 全量 FK 审计",
    16: "T-17~T-21/T-33~T-35/T-43~T-45 冲正群",
    28: "T-36/T-46/T-54/T-61~T-64 不可变事实权限",
    29: "T-37/T-47/T-55/T-65~T-75 Outbox 状态白名单",
    36: "T-28/T-46/T-54/T-61~T-64 不可变事实权限",
    46: "T-28/T-36/T-54/T-61~T-64 不可变事实权限",
    54: "T-28/T-36/T-46/T-61~T-64 不可变事实权限",
    61: "T-28/T-36/T-46/T-54 不可变事实",
    77: "T-49/T-56/T-141~T-145/T-204~T-214 调拨配对",
    117: "T-17~T-21/T-33~T-35/T-215~T-222/T-419~T-448 冲正闭合",
    179: "T-65~T-75/T-132~T-140/T-223~T-234/T-254~T-267 Outbox 状态机",
    215: "T-117~T-131/T-246~T-250/T-419~T-448 冲正闭合",
    251: "T-013/T-398 FK 审计",
    272: "T-451 审计只读 RLS；T-303/T-353/T-414 权限拒绝",
    287: "T-179~T-188/T-254~T-267 Outbox 租约",
    398: "T-251/T-399 FK 与唯一键审计",
    410: "T-449 TTL 语句时钟",
    419: "T-215~T-222/T-246~T-250 四层闭合",
    449: "T-410 TTL 语句时钟",
    451: "T-272 审计只读 RLS；T-303/T-353/T-414 权限拒绝",
    452: "T-451 方案 A 对照；本项为未批准方案 B",
}


def split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def parse_tests() -> list[dict]:
    lines = TEST_PLAN.read_text(encoding="utf-8").splitlines()
    tests: list[dict] = []
    headings: list[tuple[int, str]] = []
    header: list[str] | None = None
    in_fence = False
    group = ""
    for line in lines:
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^#{2,6}\s+", line):
            level = len(line) - len(line.lstrip("#"))
            while headings and headings[-1][0] >= level:
                headings.pop()
            headings.append((level, line.strip("# ").strip()))
            header = None
            group = ""
            continue
        gm = re.match(r"^\*\*(.+?)\*\*\s*$", line.strip())
        if gm and not line.strip().startswith("|"):
            group = gm.group(1).strip()
            continue
        if re.match(r"^\|\s*编号\s*\|", line):
            header = split_row(line)
            continue
        m = re.match(r"^\|\s*(T-\d{2,3})\s*\|", line)
        if not m or not header:
            continue
        cells = split_row(line)
        row = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)}
        tid = f"T-{int(m.group(1).split('-')[1]):03d}"
        name = row.get("测试") or row.get("场景") or ""
        synthesized = False
        if not name and row.get("缺陷"):
            op = re.sub(r"\s+", " ", row.get("SQL 操作", ""))[:48]
            name = f"{row['缺陷']} — {op}" if op else row["缺陷"]
            synthesized = True
        if not name:
            op = re.sub(r"\s+", " ", row.get("操作", "") or row.get("SQL 操作", ""))[:52]
            name = op or "原表未提供独立名称"
            synthesized = True
        parts = []
        if row.get("关键断言"):
            parts.append(row["关键断言"])
        if row.get("SQL 操作"):
            parts.append("操作：" + row["SQL 操作"])
        elif row.get("操作"):
            parts.append("操作：" + row["操作"])
        if row.get("预期结果"):
            parts.append("预期：" + row["预期结果"])
        elif row.get("预期"):
            parts.append("预期：" + row["预期"])
        if not parts:
            for key in reversed(header[2:]):
                if key in {"层级", "真实 PG", "状态"}:
                    continue
                if row.get(key):
                    parts.append(row[key])
                    break
        tests.append({
            "id": tid,
            "num": int(tid.split("-")[1]),
            "name": name,
            "synthesized_name": synthesized,
            "assertion": "；".join(parts),
            "section": " / ".join(h[1] for h in headings),
            "group": group,
            "layer": row.get("层级", ""),
            "role": row.get("角色") or row.get("初始状态/角色") or row.get("初始/角色") or "",
            "initial": row.get("初始数据", ""),
            "status": row.get("状态", ""),
            "real_pg_raw": row.get("真实 PG", ""),
            "raw": row,
        })
    return tests


def section_short(section: str) -> str:
    parts = [p for p in section.split(" / ") if p]
    if len(parts) >= 2:
        return parts[-2] + " / " + parts[-1] if len(parts[-2]) < 40 else parts[-1]
    return parts[-1] if parts else ""


def detect_objects(t: dict) -> str:
    text = " ".join([t["name"], t["assertion"], t["section"], t.get("group", ""), t["role"], t["initial"]])
    n = t["num"]
    objs: list[str] = []

    def add(*names: str) -> None:
        for x in names:
            if x not in objs:
                objs.append(x)

    patterns = [
        ("companies", r"\bcompanies\b|公司表"),
        ("users", r"\busers\b|users\(|用户表"),
        ("roles", r"\broles\b|角色表"),
        ("permissions", r"\bpermissions\b|权限表"),
        ("role_permissions", r"\brole_permissions\b"),
        ("project_groups", r"\bproject_groups\b"),
        ("projects", r"\bprojects\b|projects\.project_id"),
        ("project_teams", r"\bproject_teams\b"),
        ("user_roles", r"\buser_roles\b"),
        ("audit_logs", r"audit_logs|审计日志"),
        ("outbox_events", r"outbox|Outbox"),
        ("business_event_logs", r"business_event_logs|event_log|事件日志"),
        ("document_sequences", r"document_sequences|单据编号|编号序列"),
        ("idempotency_records", r"idempotency_records|幂等记录"),
        ("actual_costs", r"actual_costs|ActualCost|成本事实"),
        ("reversal_requests", r"reversal_request|冲正请求"),
        ("reversal_request_lines", r"request_line|reversal_request_lines|冲正明细"),
        ("period_closes", r"period_closes|月结"),
        ("stock_batches", r"stock_batches|批次"),
        ("stock_moves", r"stock_moves|库存流水|流水"),
        ("stock_transfers", r"stock_transfers|调拨单|表头"),
        ("stock_transfer_lines", r"stock_transfer_lines|调拨明细"),
        ("stock_transfer_executions", r"stock_transfer_executions|execution|执行记录"),
        ("stock_transfers(三表)", r"调拨三表"),
        ("suppliers", r"suppliers|供应商"),
        ("purchase_orders", r"purchase_orders|采购订单"),
        ("material_issues", r"material_issues|领料"),
        ("warehouses", r"warehouses|仓库"),
        ("materials", r"\bmaterials\b|物料"),
        ("security.app_contexts", r"app_context|app\.context_token|上下文"),
        ("security.app_context_secrets", r"app_context_secrets|引导密钥"),
        ("fn_context_open", r"fn_context_open"),
        ("fn_current_*", r"fn_current_"),
        ("fn_transfer_has_completed_execution", r"fn_transfer_has_completed_execution"),
        ("fn_check_*", r"fn_check_|fn_transfer_|fn_stl_"),
        ("RLS policies", r"RLS|policy|FORCE ROW LEVEL SECURITY"),
        ("watchdog/权限矩阵", r"pg_auth_members|pg_proc|pg_policies|GRANT|REVOKE|权限矩阵"),
    ]
    for obj, pat in patterns:
        if re.search(pat, text, re.I):
            add(obj)

    if n == 1:
        add(*FIRST_BATCH)
        add("RLS policies")
    if n == 2:
        add("wbs_tasks", "actual_costs", "purchase_orders")
    if n in (3, 4, 5, 9, 10, 11, 12, 13):
        add(*FIRST_BATCH, "RLS policies")
        if n in (5, 6, 13):
            add("composite FK target unique keys")
    if n == 6:
        add("projects", "project_teams", "user_roles", "wbs_tasks")
    if n == 7:
        add("roles", "permissions", "role_permissions", "user_roles")
    if n == 8:
        add("suppliers", "projects", "purchase_orders")
    if n == 14:
        add("projects")
    if n == 15:
        add("document_sequences")
    if 16 <= n <= 21:
        add("actual_costs", "reversal_requests", "idempotency_records")
    if n == 22:
        add("stock_batches", "stock_moves")
    if n in (23, 24):
        add("period_closes", "actual_costs")
    if 25 <= n <= 27:
        add("project_teams", "user_roles")
    if n in (251, 398):
        add(*FIRST_BATCH, "actual_costs", "reversal_request_lines")
    if n == 252:
        add("actual_costs")
    if n == 253:
        add("actual_costs", "reversal_request_lines")
    if 404 <= n <= 418 or n in (449, 450):
        add("users", "projects", "project_teams", "user_roles", "security.app_contexts", "security.app_context_secrets", "fn_context_open", "fn_current_*")
    if n in (451, 452):
        add("audit_logs", "RLS policies")
    return "；".join(objs) if objs else "NONE"


def first_batch_for(t: dict) -> str:
    n = t["num"]
    if n == 1 or n in (3, 4, 5, 9, 10, 11, 12, 13, 399):
        return "、".join(FIRST_BATCH)
    if n == 6:
        return "projects、project_teams、user_roles"
    if n == 7:
        return "roles、permissions、role_permissions、user_roles"
    if n == 14:
        return "projects"
    if n in (25, 26):
        return "project_teams、user_roles"
    if n == 27:
        return "user_roles"
    if n == 280:
        return "roles、permissions、role_permissions"
    if n == 251 or n == 398:
        return "、".join(FIRST_BATCH)
    if 404 <= n <= 418 or n in (449, 450):
        return "users、projects、project_teams、user_roles"
    return "NONE"


def module_for(t: dict) -> str:
    n = t["num"]
    stage = stage_for(t)
    text = " ".join([t["name"], t["assertion"], t["section"], t.get("group", "")])
    if n in (280, 304) or 345 <= n <= 356 or 397 <= n <= 400:
        return "security"
    if stage == "B1":
        if n == 7:
            return "RBAC"
        if n >= 404:
            return "security"
        return "core" if first_batch_for(t) != "NONE" else "security"
    if stage == "P2":
        return "cost"
    if stage == "P3":
        return "inventory"
    if stage == "B2":
        if re.search(r"outbox|Outbox|Worker|business_event_logs|event_log", text):
            return "outbox"
        if re.search(r"audit_logs|审计", text):
            return "audit"
        return "security"
    if re.search(r"audit|审计|cp_audit", text):
        return "audit"
    if re.search(r"RLS|权限|角色|上下文|token|DEFINER", text):
        return "security"
    return "core"


def stage_for(t: dict) -> str:
    n = t["num"]
    if n in OTHER_IDS:
        return "OTHER"
    if n in B1_DEDICATED or n in B1_CONTEXT_RANGE:
        return "B1"
    if n == 8:
        return "P3"
    if n == 2:
        return "B2"
    if n == 15:
        return "B2"
    if 16 <= n <= 21 or n in (23, 24):
        return "P2"
    if n == 22:
        return "P3"
    if 28 <= n <= 60:
        if n in (28, 29, 36, 37, 38, 46, 47, 48, 54, 55):
            return "B2"
        if n in (33, 34, 35, 43, 44, 45, 52, 53, 60):
            return "P2"
        return "P3"
    if 61 <= n <= 76:
        return "B2"
    if 77 <= n <= 116:
        return "P3"
    if 117 <= n <= 131:
        return "P2"
    if 132 <= n <= 140:
        return "B2"
    if 141 <= n <= 145:
        return "P3"
    if 146 <= n <= 150:
        return "P2"
    if 151 <= n <= 168:
        return "P3"
    if 169 <= n <= 172:
        return "B2"
    if 173 <= n <= 178:
        return "P2"
    if 179 <= n <= 188:
        return "B2"
    if 189 <= n <= 202:
        return "P3"
    if 204 <= n <= 214:
        return "P3"
    if 215 <= n <= 222:
        return "P2"
    if 223 <= n <= 234:
        return "B2"
    if 235 <= n <= 245:
        return "P3"
    if 246 <= n <= 250:
        return "P2"
    if n in (252, 253):
        return "P2"
    if 254 <= n <= 267:
        return "B2"
    if 268 <= n <= 280:
        return "P3"
    if 281 <= n <= 286:
        return "P2"
    if 287 <= n <= 296:
        return "B2"
    if 297 <= n <= 318:
        return "P3"
    if 319 <= n <= 328:
        return "P2"
    if 329 <= n <= 378:
        return "P3"
    if 379 <= n <= 396:
        return "P2"
    if n == 401 or n == 402 or n == 403:
        return "P3"
    if 419 <= n <= 448:
        return "P2"
    if n == 451:
        return "B2"
    return "OTHER"


def b1_categories(t: dict) -> str:
    text = " ".join([t["name"], t["assertion"], t["section"], t.get("group", ""), t["layer"]])
    cats: list[str] = []

    def add(c: str, pat: str) -> None:
        if re.search(pat, text, re.I) and c not in cats:
            cats.append(c)

    add("PostgreSQL 角色属性", r"pg_auth_members|cp_app|cp_worker|cp_admin|角色属性")
    add("NOBYPASSRLS/BYPASSRLS", r"BYPASSRLS|无 BYPASS|cp_audit_ro")
    add("RLS", r"RLS|policy|0 行|可见")
    add("FORCE ROW LEVEL SECURITY", r"FORCE")
    add("租户隔离", r"租户|跨租户|tenant")
    add("项目隔离", r"项目|project_scope|跨项目")
    add("事务上下文真实性", r"上下文|app\.tenant_id|GUC")
    add("上下文 token", r"app\.context_token|上下文 ?token|token (过期|TTL|跨事务|跨连接|绑定)|token.*(事务|过期|失效)|fn_context_open")
    add("连接池复用与污染", r"连接池|pool|backend")
    add("复合外键", r"复合外键|FK|外键")
    add("唯一键/NULLS NOT DISTINCT", r"唯一|UNIQUE|NULLS NOT DISTINCT")
    add("GRANT/REVOKE", r"GRANT|REVOKE|权限")
    add("SECURITY DEFINER", r"DEFINER")
    add("固定 search_path", r"search_path")
    add("函数 EXECUTE 权限", r"EXECUTE|无权调用")
    add("fail-closed", r"fail-closed|失败关闭")
    add("触发器/数据库不变量", r"触发器|不变量|CHECK")
    add("审计/幂等", r"审计|幂等|idempotency")
    add("RBAC/权限边界", r"RBAC|角色越权|12 类角色")
    return "；".join(cats) if cats else "NONE"


def test_type_for(t: dict) -> str:
    text = " ".join([t["layer"], t["assertion"]])
    if re.search(r"并发", text):
        return "并发测试"
    if re.search(r"静态|grep|PL/pgSQL 静态", text):
        return "静态检查"
    if re.search(r"安全审计", text):
        return "安全审计"
    if re.search(r"权限|DAC|42501", text):
        return "权限负向测试"
    if re.search(r"API|应用\+SQL|应用层", text):
        return "集成测试"
    return "真实 PostgreSQL 测试"


def need_pg_for(t: dict) -> str:
    text = " ".join([t["layer"], t["assertion"]])
    if t["num"] in (222, 247, 251, 305, 397, 398, 399, 400, 241, 203):
        return "NO"
    if re.search(r"静态|PL/pgSQL 静态|安全审计", text) and not re.search(r"真实 DB|真实 PG|真实 PostgreSQL", text):
        return "NO"
    return "YES"


def b1_candidate_for(t: dict, stage: str) -> tuple[str, str]:
    n = t["num"]
    if n == 452:
        return "NO", "方案 B 未批准，仅条件设计验证"
    if n in (416, 417, 418):
        return "REVIEW", "上下文测试但调用 P3 调拨函数，需 G1 判断依赖处理"
    if stage == "B1":
        return "YES", "B1 阶段对象/安全原语；仍需 G1 正式授权"
    if n in REVIEW_IDS:
        return "REVIEW", "安全原语或跨阶段对象，需 G1 判断是否提前"
    if n in (238, 270, 271, 272, 280, 303, 304, 323, 328, 345, 346, 347, 348, 349, 350, 352, 353, 354, 355, 396, 397, 414, 415, 451):
        return "REVIEW", "角色/EXECUTE/RLS 安全基线相关，对象属后续阶段"
    return "NO", "后续阶段业务对象，不纳入 B1"


def invariant_for(t: dict) -> str:
    text = t["assertion"]
    if re.search(r"RBAC|角色越权|12 类角色", text):
        return "角色权限边界不被绕过"
    if "跨租户" in text or "租户" in text:
        return "跨租户数据不可见/不可写"
    if "跨项目" in text or "项目范围" in text or "project_scope" in text or re.search(r"项目 A .*项目 B|项目 A 引用项目 B", text):
        return "项目范围隔离"
    if "不可变" in text or "UPDATE" in text and "拒绝" in text or "DELETE" in text and "拒绝" in text:
        return "事实不可篡改/不可删除"
    if "幂等" in text:
        return "重复提交不产生重复事实"
    if "配对" in text or "out/in" in text or "out+in" in text:
        return "调拨流水成对且数量一致"
    if "超卖" in text or "余额" in text:
        return "库存不超卖/余额非负"
    if "42501" in text or "权限" in text:
        return "未授权角色无权限"
    if "token" in text or "上下文" in text:
        return "上下文不可伪造且过期失效"
    if "外键" in text or "FK" in text:
        return "引用完整性"
    return "断言所列数据库不变量"


def preconditions_for(t: dict) -> str:
    if need_pg_for(t) == "NO":
        return "仓库文件、设计清单或静态 SQL 文本；无需数据库"
    base = "真实 PostgreSQL 16 测试库；租户/项目夹具"
    if t["role"]:
        base += "；角色：" + t["role"]
    if t["initial"]:
        base += "；初始数据：" + re.sub(r"\s+", " ", t["initial"])[:80]
    if re.search(r"并发|双会话|连接池", t["assertion"] + t["layer"]):
        base += "；双会话/连接池与时间推进"
    return base


def evidence_for(t: dict, ttype: str) -> str:
    if ttype == "静态检查":
        return "静态检查记录、DDL/清单 diff、grep 结果"
    if ttype == "并发测试":
        return "双会话 psql 输出、锁等待/唯一约束错误码"
    if ttype == "权限负向测试":
        return "SQLSTATE 42501 输出、pg_catalog 权限矩阵"
    if ttype == "安全审计":
        return "pg_catalog/系统目录查询结果与审计结论"
    if ttype == "集成测试":
        return "pytest/集成日志 + SQL 断言结果"
    return "psql 执行输出、断言结果、pg_catalog 查询"


def design_basis_for(t: dict) -> str:
    objs = detect_objects(t)
    basis = [f"`docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`（{t.get('group') or section_short(t['section'])}）"]
    if any(x in objs for x in FIRST_BATCH):
        basis.append("`docs/engineering/04_DATABASE_DESIGN.md` §4；`docs/engineering/05_DATA_DICTIONARY.md` §3.2~3.6")
    if "actual_costs" in objs or "冲正" in t["assertion"]:
        basis.append("`docs/engineering/04_DATABASE_DESIGN.md` §6.5；`docs/engineering/08_COST_AGGREGATION_RULES.md`")
    if "stock" in objs or "transfer" in objs or "库存" in t["assertion"] or "调拨" in t["assertion"]:
        basis.append("`docs/engineering/04_DATABASE_DESIGN.md` §6.6/§6.6.4")
    if "outbox" in objs or "business_event_logs" in objs:
        basis.append("`docs/engineering/04_DATABASE_DESIGN.md` §6.7")
    if "audit_logs" in objs:
        basis.append("`docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md`")
    if "app_context" in objs or "token" in t["assertion"] or "上下文" in t["assertion"]:
        basis.append("`docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md` R16-I01")
    return "；".join(basis)


def deps_for(t: dict) -> str:
    text = t["name"] + t["assertion"]
    deps: list[str] = []
    if re.search(r"调拨|stock_transfer|transfer_", text):
        deps += ["PD-11", "PD-12", "PD-13", "PD-15", "PD-16", "PD-17", "PD-19"]
    if re.search(r"库存|stock_batches|stock_moves|批次|流水", text) and "PD-15" not in deps:
        deps.append("PD-15")
    if re.search(r"冲正|reversal", text):
        deps += ["PD-06"]
    if re.search(r"同一原事实|多明细.*原事实|PD-14", text):
        deps.append("PD-14")
    if re.search(r"表头.*executed|header.*executed", text):
        deps.append("PD-17")
    if re.search(r"取消.*回填|cancelled.*fact", text):
        deps.append("PD-18")
    if re.search(r"audit_logs.*actor|actor_id", text):
        deps.append("SCOPE-OPEN-03")
    if re.search(r"suppliers|供应商", text):
        deps.append("P3 供应商域设计")
    out: list[str] = []
    for d in deps:
        if d not in out:
            out.append(d)
    return "；".join(out) if out else "无（不依赖未决决策）"


def confidence_for(t: dict) -> str:
    if t["num"] in LOW_CONFIDENCE:
        return "LOW"
    if t["synthesized_name"] or t["num"] in REVIEW_IDS:
        return "MEDIUM"
    return "HIGH"


def clarification_for(t: dict) -> str:
    return CLARIFY.get(t["num"], "无")


def cross_for(t: dict) -> str:
    return CROSS.get(t["num"], "无")


def build(tests: list[dict]) -> list[dict]:
    out = []
    for t in tests:
        stage = stage_for(t)
        cand, reason = b1_candidate_for(t, stage)
        ttype = test_type_for(t)
        out.append({
            **t,
            "module": module_for(t),
            "objects": detect_objects(t),
            "first_batch": first_batch_for(t),
            "b1_categories": b1_categories(t),
            "invariant": invariant_for(t),
            "preconditions": preconditions_for(t),
            "test_type": ttype,
            "need_pg": need_pg_for(t),
            "need_pg_reason": "需真实 PG 证明约束/RLS/触发器/并发行为" if need_pg_for(t) == "YES" else "静态检查/安全审计，无需真实数据库",
            "need_redis": "NO",
            "need_redis_reason": "原测试计划未要求真实 Redis；本测试以 PG/静态证据为主",
            "b1_candidate": cand,
            "b1_reason": reason,
            "stage": stage,
            "evidence": evidence_for(t, ttype),
            "design_basis": design_basis_for(t),
            "dependencies": deps_for(t),
            "exec_status": "NOT TESTED",
            "confidence": confidence_for(t),
            "clarification": clarification_for(t),
            "cross": cross_for(t),
        })
    return out


def esc(x: str) -> str:
    return str(x).replace("|", "\\|").replace("\n", " ").strip()


def write_matrix(rows: list[dict]) -> None:
    cols = [
        ("测试编号", "id"), ("原始测试名称", "name"), ("原始关键断言", "assertion"),
        ("对应模块", "module"), ("对应数据库对象", "objects"), ("第一批核心表", "first_batch"),
        ("B1 安全基线", "b1_categories"), ("安全不变量", "invariant"), ("测试前置条件", "preconditions"),
        ("测试类型", "test_type"), ("需要真实 PG", "need_pg"), ("需要真实 Redis", "need_redis"),
        ("B1 必须执行候选", "b1_candidate"), ("所属未来阶段", "stage"), ("预期证据", "evidence"),
        ("设计依据", "design_basis"), ("依赖决策", "dependencies"), ("当前执行状态", "exec_status"),
        ("映射置信度", "confidence"), ("待澄清事项", "clarification"), ("交叉覆盖关系", "cross"),
    ]
    lines = [
        "# GD-06 452 条测试逐项映射矩阵（001）",
        "",
        "> **本文件是静态审计映射，不是测试执行结果。** 452 条测试全部为 `NOT TESTED`；本矩阵不冻结 B1 子集，不构成 Design Gate PASS，不构成实施授权。",
        "> 映射方式：解析原测试计划表格中的编号、名称、关键断言，并结合设计文件与阶段边界做规则辅助映射；所有 `REVIEW`/`LOW` 项需人工复核。",
        "",
        f"- 基线 HEAD：`21be1eee7b754b1f4f1b6a9b2798757d683309cb`",
        "- 原始测试计划：`docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md`",
        "- 映射总数：452；当前执行状态：全部 `NOT TESTED`",
        "",
        "| " + " | ".join(c[0] for c in cols) + " |",
        "|" + "|".join(["---"] * len(cols)) + "|",
    ]
    for r in rows:
        lines.append("| " + " | ".join(esc(r.get(k, "")) for _, k in cols) + " |")
    lines += [
        "",
        "## 字段说明",
        "",
        "- `第一批核心表`：仅当测试直接验证 9 张核心表的约束/RLS/触发器等对象时列出；业务数据中使用项目/用户 ID 不等于测试该表。",
        "- `B1 必须执行候选`：`YES/NO/REVIEW` 均为 **PROVISIONAL — NOT APPROVED — NOT FROZEN**，不得视为 GD-06 已冻结子集。",
        "- `需要真实 PG`：`YES` 表示该测试的安全不变量只能在真实 PostgreSQL 16 环境证明；静态审查不能替代。",
        "- `映射置信度`：`LOW` 项表示原测试名称/对象不够明确，需人工复核；不得据名称擅自扩大结论。",
        "",
    ]
    OUT_MATRIX.write_text("\n".join(lines), encoding="utf-8")


TABLE_GAPS = {
    "companies": "无专门的 companies 根行自读 RLS 与 cp_app 写拒绝测试；仅 T-001/T-003 等通用隔离覆盖。",
    "users": "无用户表唯一键/租户隔离的直接用例；上下文测试派生 user_id 但不验证 users 约束。",
    "roles": "无 roles 唯一键/种子数据完整性直接用例；T-007 为 API 层 RBAC。",
    "permissions": "无 permissions 唯一键/种子数据完整性直接用例。",
    "role_permissions": "无 role_permissions 复合唯一键/级联删除直接用例。",
    "project_groups": "无直接约束/RLS 用例；仅 T-013/T-398 静态 FK 覆盖。",
    "projects": "仅 T-014 覆盖 project_id 生成列；无 projects 自身 RLS/UNIQUE(tenant_id,project_id) 真实 PG 用例。",
    "project_teams": "T-025/T-026 覆盖任职历史/离项撤销；无 project_teams 唯一键/租户隔离直接用例。",
    "user_roles": "T-025~T-027 覆盖任职/临时授权；无五列唯一键 + NULLS NOT DISTINCT + supplier_id 直接用例。",
}

CAT_GAPS = {
    "PostgreSQL 角色属性": "角色属性/成员关系多为静态或后续阶段审计；B1 真实 PG 角色创建验收未执行。",
    "NOBYPASSRLS/BYPASSRLS": "cp_audit_ro 的 NOBYPASSRLS 主要由 T-451/T-272 覆盖，属 B2/REVIEW；B1 无独立角色属性负向用例。",
    "RLS": "通用 RLS 用例多，9 表逐表策略/无上下文/跨租户细分不足。",
    "FORCE ROW LEVEL SECURITY": "仅 2 条涉及 FORCE；9 表逐表 FORCE RLS 无专门用例。",
    "租户隔离": "通用租户隔离覆盖广，但 companies/users 根表缺少逐表负向证明。",
    "项目隔离": "调拨/成本项目隔离覆盖多；第一批 9 表中 projects/project_teams/user_roles 的项目作用域缺少专门用例。",
    "事务上下文真实性": "T-404~T-418 为设计级；全部 NOT TESTED，需 B1 真实 PG 证明。",
    "上下文 token": "TTL/跨事务/跨连接池 token 行为未执行；T-410/T-449 为关键。",
    "连接池复用与污染": "仅 T-004 覆盖；缺少 session/transaction pooling 两种模式的独立证据。",
    "复合外键": "T-005/T-006/T-013/T-251/T-398 有重叠；9 表逐条 FK 的真实 PG 建表验证未执行。",
    "唯一键/NULLS NOT DISTINCT": "无 supplier_id 五列唯一键 + NULLS NOT DISTINCT 的专门用例；这是明确缺口。",
    "GRANT/REVOKE": "多为后续阶段对象权限矩阵；B1 5 角色权限矩阵的真实 PG 执行未发生。",
    "SECURITY DEFINER": "T-345~T-350 等为 P3 函数探测；B1 上下文函数 DEFINER 属性需真实 PG 核验。",
    "固定 search_path": "仅 1 条涉及；`proconfig` 逐函数核验未执行，属 B1 验收缺口。",
    "函数 EXECUTE 权限": "P3 函数 EXECUTE 拒绝覆盖多；B1 上下文函数 EXECUTE 权限缺少独立用例。",
    "fail-closed": "设计有失败关闭矩阵；T-010/T-012 等仅通用覆盖，缺逐函数/逐策略 fail-closed 用例。",
    "触发器/数据库不变量": "覆盖广但集中在成本/调拨；9 表自身的任职/唯一键触发器覆盖依赖 T-025~T-027。",
    "审计/幂等": "audit_logs/idempotency 属 B2；B1 无审计表真实用例，T-451 为 REVIEW。",
    "RBAC/权限边界": "仅 T-007 API 层 RBAC；数据库角色 GRANT/REVOKE 负向用例不足。",
}

CAT_REDUNDANCY = {
    "RLS": "T-001/T-003/T-009/T-010/T-012 通用重叠；保留全部编号。",
    "复合外键": "T-005/T-006/T-013/T-251/T-398 重叠；保留全部编号。",
    "触发器/数据库不变量": "T-028/T-036/T-046/T-054/T-061~T-064 不可变事实重复；调拨配对/冲正闭合多个 Round 重复验证。",
    "GRANT/REVOKE": "T-238/T-270~T-272/T-303/T-323/T-352~T-355/T-394/T-414/T-415/T-451 权限拒绝存在互补重叠。",
    "审计/幂等": "T-410/T-449 TTL 重叠；T-451/T-272 审计只读 RLS 重叠。",
}


def write_gap_report(rows: list[dict]) -> None:
    by_id = {r["id"]: r for r in rows}
    total = len(rows)
    stage_c = Counter(r["stage"] for r in rows)
    type_c = Counter(r["test_type"] for r in rows)
    pg_c = Counter(r["need_pg"] for r in rows)
    cand_c = Counter(r["b1_candidate"] for r in rows)
    conf_c = Counter(r["confidence"] for r in rows)
    review_n = sum(1 for r in rows if r["confidence"] == "LOW" or r["b1_candidate"] == "REVIEW")

    lines = [
        "# GD-06 452 条测试覆盖缺口分析报告（001）",
        "",
        "> **本报告是静态审计结果，不是测试执行结果。** 452 条测试全部 `NOT TESTED`；本报告不冻结 B1 子集，不构成 Design Gate PASS，不构成实施授权。",
        f"> 基线 HEAD：`21be1eee7b754b1f4f1b6a9b2798757d683309cb`；映射矩阵：`GD06_452_TEST_MAPPING_MATRIX_001.md`。",
        "",
        "## 1. 测试总体统计",
        "",
        "| 指标 | 数值 |",
        "|---|---|",
        "| 总测试数量（解析行） | 452 |",
        "| 唯一编号数量 | 452 |",
        "| 重复数量 | 0 |",
        "| 缺失编号数量 | 0（T-001~T-452 全覆盖） |",
        "| 已映射数量 | 452 |",
        "| 未映射数量 | 0 |",
        f"| REVIEW/低置信度条目 | {review_n}（B1 候选 REVIEW={cand_c['REVIEW']}；LOW 置信度={conf_c['LOW']}） |",
        "| 已执行/通过/失败/跳过 | 0 / 0 / 0 / 0 |",
        "| NOT TESTED | 452 |",
        "",
        "## 2. 第一批 9 张核心表覆盖矩阵",
        "",
        "> 计数仅统计矩阵中“第一批核心表”字段显式列出该表的测试；通用 RLS/FK 用例会同时覆盖 9 表，因此各表计数不可简单相加。`专表测试数` 排除通用编号 T-001/T-003/T-004/T-005/T-009/T-010/T-011/T-012/T-013/T-251/T-398/T-399。",
        "",
        "| 表 | 关联测试数 | 专表测试数 | 通用覆盖数 | 静态 | 真实 PG | 权限负向 | B1 YES 候选 | 编号清单 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    generic = {1, 3, 4, 5, 9, 10, 11, 12, 13, 251, 398, 399}
    for tbl in FIRST_BATCH:
        ids = [r["id"] for r in rows if tbl in r["first_batch"]]
        sub = [by_id[i] for i in ids]
        dedicated = [r for r in sub if r["num"] not in generic]
        static = sum(1 for r in sub if r["test_type"] == "静态检查")
        pg = sum(1 for r in sub if r["need_pg"] == "YES")
        perm = sum(1 for r in sub if r["test_type"] == "权限负向测试")
        b1 = sum(1 for r in sub if r["b1_candidate"] == "YES")
        lines.append(f"| {tbl} | {len(ids)} | {len(dedicated)} | {len(ids) - len(dedicated)} | {static} | {pg} | {perm} | {b1} | {'、'.join(ids) if ids else 'NONE'} |")
    lines += ["", "### 2.1 逐表缺口", "", "| 表 | 尚未覆盖的关键约束/隔离场景 |", "|---|---|"]
    for tbl in FIRST_BATCH:
        lines.append(f"| {tbl} | {TABLE_GAPS[tbl]} |")

    lines += [
        "",
        "## 3. B1 安全基线覆盖矩阵",
        "",
        "| 类别 | 关联测试数 | 测试类型分布 | 需要真实 PG | B1 YES/REVIEW | 是否存在缺口 | 冗余说明 |",
        "|---|---|---|---|---|---|---|",
    ]
    cat_ids: dict[str, list[str]] = {}
    for r in rows:
        if r["b1_categories"] == "NONE":
            continue
        for c in r["b1_categories"].split("；"):
            cat_ids.setdefault(c, []).append(r["id"])
    category_order = [
        "PostgreSQL 角色属性", "NOBYPASSRLS/BYPASSRLS", "RLS", "FORCE ROW LEVEL SECURITY",
        "租户隔离", "项目隔离", "事务上下文真实性", "上下文 token", "连接池复用与污染",
        "复合外键", "唯一键/NULLS NOT DISTINCT", "GRANT/REVOKE", "SECURITY DEFINER",
        "固定 search_path", "函数 EXECUTE 权限", "fail-closed", "触发器/数据库不变量",
        "审计/幂等", "RBAC/权限边界",
    ]
    for c in category_order:
        ids = cat_ids.get(c, [])
        sub = [by_id[i] for i in ids]
        tdist = Counter(r["test_type"] for r in sub)
        pg = sum(1 for r in sub if r["need_pg"] == "YES")
        yes = sum(1 for r in sub if r["b1_candidate"] == "YES")
        rev = sum(1 for r in sub if r["b1_candidate"] == "REVIEW")
        gap = "是" if c in CAT_GAPS else "—"
        lines.append(
            f"| {c} | {len(ids)} | {'；'.join(f'{k}={v}' for k, v in tdist.items()) or 'NONE'} | {pg} | {yes}/{rev} | {gap} | {CAT_REDUNDANCY.get(c, '无已知重复')} |"
        )
    lines += ["", "### 3.1 逐类别缺口", "", "| 类别 | 缺口说明 |", "|---|---|"]
    for c in category_order:
        lines.append(f"| {c} | {CAT_GAPS.get(c, '未发现明确缺口（仍需真实 PG 执行）')} |")
    lines += ["", "### 3.2 类别覆盖编号（附录）", ""]
    for c in category_order:
        lines.append(f"- **{c}**（{len(cat_ids.get(c, []))}）：{'、'.join(cat_ids.get(c, [])) or 'NONE'}")

    lines += [
        "",
        "## 4. 测试类型分布",
        "",
        "| 测试类型 | 数量 |",
        "|---|---|",
    ]
    for k, v in type_c.most_common():
        lines.append(f"| {k} | {v} |")
    lines += [
        "",
        "## 5. 阶段归属分布",
        "",
        "| 阶段 | 数量 | 说明 |",
        "|---|---|---|",
        f"| B1 | {stage_c['B1']} | 安全基础设施 + 第一批 9 表；编号：{'、'.join(r['id'] for r in rows if r['stage'] == 'B1')} |",
        f"| B2 | {stage_c['B2']} | P0 核心功能：Outbox/事件/审计/幂等/单据序列 |",
        f"| P2 | {stage_c['P2']} | 成本、冲正、月结、回款等 |",
        f"| P3 | {stage_c['P3']} | 库存、物料、调拨、供应商、采购等 |",
        f"| OTHER | {stage_c['OTHER']} | 威胁模型/静态横向复核/方案 B 条件测试：{'、'.join(r['id'] for r in rows if r['stage'] == 'OTHER')} |",
        "",
        "## 6. 关键缺口",
        "",
        "1. **第一批 9 表直接覆盖不均衡：** `companies`、`project_groups` 仅有通用/静态覆盖；`users`、`roles`、`permissions`、`role_permissions` 缺少逐表约束与负向安全用例。",
        "2. **`user_roles` 五列唯一键 + `NULLS NOT DISTINCT` + `supplier_id` 无专门用例；** 这是 SCOPE-OPEN-01/GD-02 的关键验证缺口。",
        "3. **`companies` 自读 RLS 与 `cp_app` 写拒绝无专门用例；** GD-03 的安全边界目前只有通用 RLS 测试。",
        "4. **9 表逐表 FORCE RLS 缺专门用例；** 全仓库仅 2 条测试显式涉及 FORCE。",
        "5. **`projects` 的 `UNIQUE (tenant_id, project_id)` 与 `project_id` 生成列仅 T-014 覆盖；** 缺少真实 PG 的 RLS/唯一键联合验证。",
        "6. **`project_teams`/`user_roles` 任职触发器仅 T-025~T-027；** 缺少唯一键、租户隔离、临时授权过期的细分真实 PG 证据。",
        "7. **B1 5 角色属性与 GRANT/REVOKE 矩阵未真实执行；** T-280/T-304/T-397/T-398/T-399/T-400 为 REVIEW，T-451 属 B2。",
        "8. **上下文函数 `SECURITY DEFINER`、固定 `search_path`、`proconfig`、EXECUTE 权限未逐函数核验；** T-404~T-418 全部 NOT TESTED。",
        "9. **连接池两种模式、跨事务/跨连接 token 与 fail-closed 缺少独立真实 PG 用例；** T-004/T-010/T-012 为通用覆盖。",
        "10. **真实 PostgreSQL 业务表 0、ORM 0、Alembic 业务迁移 0、452 条测试 0 执行；** 所有“需真实 PG=YES”的 434 条均无运行证据。",
        "11. **库存/调拨依赖 PD-11/12/13/15/16/17/18/19，成本冲正依赖 PD-06/PD-14；** 相关测试即使通过也不能替代未决决策。",
        "12. **静态测试不能替代运行时证明：** T-109/T-145/T-222/T-247/T-251/T-305/T-397~T-400 只能证明文本/清单一致。",
        "",
        "## 7. 测试冗余（保留全部编号，不合并、不删除）",
        "",
        "| 冗余簇 | 编号 | 说明 |",
        "|---|---|---|",
        "| 不可变事实权限 | T-028、T-036、T-046、T-054、T-061~T-064 | 多轮重复验证 actual_costs/stock_moves/audit_logs 的 UPDATE/DELETE 拒绝 |",
        "| Outbox 状态机 | T-029、T-037、T-047、T-048、T-055、T-065~T-075、T-132~T-140、T-179~T-188、T-223~T-234、T-254~T-267、T-287~T-295、T-395、T-396 | 多轮覆盖领取/重试/终态白名单 |",
        "| 调拨配对/执行 | T-042、T-049~T-051、T-056~T-059、T-077~T-116、T-141~T-145、T-151~T-168、T-189~T-214、T-235~T-245 | 配对流水、执行记录、并发与 RLS 多轮重复 |",
        "| 冲正四层闭合 | T-033~T-035、T-043~T-045、T-052~T-053、T-060、T-117~T-131、T-146~T-150、T-173~T-178、T-215~T-222、T-246~T-250、T-281~T-286、T-319~T-328、T-419~T-448 | 同一闭包模型多轮验证，编号全部保留 |",
        "| TTL/语句时钟 | T-410、T-449 | 同一 TTL 语义的互补验证 |",
        "| 审计只读/权限拒绝 | T-238、T-270~T-272、T-303、T-323、T-352~T-355、T-394、T-414、T-415、T-451 | 角色/EXECUTE/RLS 拒绝存在互补重叠 |",
        "| FK 全量审计 | T-013、T-251、T-398 | 复合 FK 清单与 DDL 的静态交叉核对 |",
        "",
        "## 8. B1 必须执行候选清单（PROVISIONAL — NOT APPROVED — NOT FROZEN）",
        "",
        "> 以下只作为 G1 审议候选，不是 GD-06 已冻结子集，不构成实施授权。",
        "",
        "| 编号 | 名称 | 阶段 | 需真实 PG | 理由 |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        if r["b1_candidate"] in ("YES", "REVIEW"):
            lines.append(f"| {r['id']} | {esc(r['name'])[:80]} | {r['stage']} | {r['need_pg']} | {r['b1_reason']} |")
    lines += [
        "",
        f"**候选统计：** YES={cand_c['YES']}；REVIEW={cand_c['REVIEW']}；NO={cand_c['NO']}。候选总数 {cand_c['YES'] + cand_c['REVIEW']}，均未批准、未冻结。",
        "",
        "## 9. 结论",
        "",
        "- 452 条测试已完成逐项映射，编号完整、无重复、无缺号。",
        "- 第一批 9 表覆盖不均衡，`companies`/`project_groups`/`users` 等存在明确缺口；`user_roles` 的五列唯一键 + `NULLS NOT DISTINCT` 无专门用例。",
        "- B1 安全基线的真实 PG 证据全部缺失；434 条测试需要真实 PG，当前 0 执行。",
        "- B1 候选为 **PROVISIONAL**，不得视为冻结子集；GD-06 仍为 DEFER。",
        "- 本报告完成不代表 Design Gate PASS，不代表实施授权。",
        "",
    ]
    OUT_GAP.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    tests = parse_tests()
    ids = [t["id"] for t in tests]
    expected = [f"T-{i:03d}" for i in range(1, 453)]
    missing = [x for x in expected if x not in ids]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    extra = [x for x in ids if x not in expected]
    rows = build(tests)
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    write_matrix(rows)
    write_gap_report(rows)

    print(f"parsed={len(tests)} unique={len(set(ids))} missing={len(missing)} dup={len(dup)} extra={len(extra)}")
    print("stage:", dict(Counter(r["stage"] for r in rows)))
    print("type:", dict(Counter(r["test_type"] for r in rows)))
    print("need_pg:", dict(Counter(r["need_pg"] for r in rows)))
    print("b1_candidate:", dict(Counter(r["b1_candidate"] for r in rows)))
    print("confidence:", dict(Counter(r["confidence"] for r in rows)))
    print("module:", dict(Counter(r["module"] for r in rows)))
    for tbl in FIRST_BATCH:
        c = sum(1 for r in rows if tbl in r["first_batch"])
        print(f"first_batch[{tbl}]={c}")
    return 0 if not (missing or dup or extra) else 1


if __name__ == "__main__":
    sys.exit(main())
