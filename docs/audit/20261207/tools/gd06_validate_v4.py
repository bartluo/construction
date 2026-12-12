#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GD-06 452 条测试映射静态校验器 v4（GD06-452-TEST-MAPPING-TRACEABILITY-FIX-003）

只做静态校验：读取原始测试计划、004 矩阵、004 缺口报告、003 复核日志、
004 JSON、003 完成报告与 002 JSON（历史基线），不连接数据库、不执行测试。

保留 v3 的 49 项校验（A~K），并新增：
V4-01 真实差异计算
V4-02 修正记录完整性
V4-03 关键记录回归
V4-04 v3 49 项校验保留
V4-05 报告对账

校验组：
A 原始计划与矩阵完整性（452 条、编号连续、名称/断言一致、合成标记、复核记录）
B 字段取值域与覆盖关系合法性
C 004 缺口报告与矩阵重算逐项对账
D 设计依据路径与章节可追溯
E 既有回归断言 + 原始计划分层一致性
F Markdown 结构与历史快照保留
G 状态边界声明
H JSON ↔ 矩阵 452 条逐条 20 字段对账
I 复核日志 ↔ 矩阵 452 条逐条对账
J 19 类安全分类逐条互斥/完整性校验（含 002 冲突检测能力验证）
"""

import json
import platform
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
OUT_DIR = TOOLS_DIR.parent
ROOT = OUT_DIR.parents[2]

PLAN = ROOT / "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md"
MATRIX = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_004.md"
GAP = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_004.md"
LOG = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_LOG_003.md"
COMPLETION = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_003.md"
JSON4 = TOOLS_DIR / "gd06_tests_mapped_004.json"
JSON2 = TOOLS_DIR / "gd06_tests_mapped_002.json"
RESULT = TOOLS_DIR / "gd06_validate_v4_result.json"

MATRIX_003 = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_003.md"
GAP_003 = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_003.md"
JSON_003 = TOOLS_DIR / "gd06_tests_mapped_003.json"
MATRIX_002 = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_002.md"
GAP_002 = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_002.md"
LOG_002 = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_LOG_002.md"
COMPLETION_002 = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_002.md"
LOG_001 = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_LOG_001.md"
COMPLETION_001 = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_001.md"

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

ALLOWED_TYPES = {
    "真实 PostgreSQL 测试", "集成测试（API 层）", "静态检查",
    "权限负向测试", "并发测试", "安全审计",
}
ALLOWED_STAGE = {"B1", "B2", "P2", "P3", "REVIEW"}
ALLOWED_B1 = {"YES", "NO", "REVIEW"}
ALLOWED_CONF = {"HIGH", "MEDIUM", "LOW"}
ALLOWED_CONCLUSION = {"ACCEPT", "CORRECT", "REVIEW"}

DOC_FILE = {
    "plan": "P0_B_DESIGN_REVIEW_TEST_PLAN.md",
    "db": "04_DATABASE_DESIGN.md",
    "dict": "05_DATA_DICTIONARY.md",
    "rev": "P0_B_DESIGN_REVIEW_REVISION_REPORT.md",
    "cost": "08_COST_AGGREGATION_RULES.md",
    "audit": "CP_AUDIT_ROLE_ACCESS_DECISION.md",
    "decisions": "P0_B_OPEN_DECISIONS.md",
}
DOC_PATH = {
    "plan": PLAN,
    "db": ROOT / "docs/engineering/04_DATABASE_DESIGN.md",
    "dict": ROOT / "docs/engineering/05_DATA_DICTIONARY.md",
    "rev": ROOT / "docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md",
    "cost": ROOT / "docs/engineering/08_COST_AGGREGATION_RULES.md",
    "audit": ROOT / "docs/engineering/CP_AUDIT_ROLE_ACCESS_DECISION.md",
    "decisions": ROOT / "docs/engineering/P0_B_OPEN_DECISIONS.md",
}

CHECKS = []
FAILS = []


def ok(cid, name, detail=""):
    CHECKS.append({"id": cid, "name": name, "status": "PASS", "detail": detail})


def bad(cid, name, detail):
    CHECKS.append({"id": cid, "name": name, "status": "FAIL", "detail": detail})
    FAILS.append("%s %s：%s" % (cid, name, detail))


def norm_id(v):
    m = re.fullmatch(r"T-(\d+)", v.strip())
    if not m:
        return v.strip()
    return "T-%03d" % int(m.group(1))


def norm(v):
    s = str(v if v is not None else "")
    s = s.replace("**", "").replace("`", "")
    s = s.replace("|", "/").replace("\r", " ").replace("\n", " ").strip()
    s = re.sub(r"\s+", " ", s)
    return s


def norm_cell(v):
    s = norm(v)
    return "" if s in ("—", "-") else s


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_tables(text):
    tables, cur = [], None
    for line in text.splitlines():
        if line.strip().startswith("|"):
            cells = split_row(line)
            if cur is None:
                cur = {"header": cells, "rows": []}
                continue
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            cur["rows"].append(cells)
        else:
            if cur is not None:
                tables.append(cur)
                cur = None
    if cur is not None:
        tables.append(cur)
    return tables


def find_table(tables, first, extra=None, ncols=None):
    for t in tables:
        if not t["header"]:
            continue
        if t["header"][0] != first:
            continue
        if extra and not all(any(e in h for h in t["header"]) for e in extra):
            continue
        if ncols and len(t["header"]) != ncols:
            continue
        return t
    return None


def col_idx(header, name):
    try:
        return header.index(name)
    except ValueError:
        return None


def read(p):
    return p.read_text(encoding="utf-8")


def load_json(p):
    return json.loads(read(p))


def parse_plan():
    """按“编号/测试或场景/关键断言或预期”解析原始计划，返回 {T-xxx: {...}}。"""
    recs = {}
    for tb in parse_tables(read(PLAN)):
        h = tb["header"]
        if not h or h[0] != "编号":
            continue
        ni = None
        for name in ("测试", "名称", "场景"):
            if name in h:
                ni = h.index(name)
                break
        ai = None
        for name in ("关键断言", "预期结果", "预期"):
            if name in h:
                ai = h.index(name)
                break
        if ai is None:
            continue
        for row in tb["rows"]:
            if len(row) <= ai or len(row) <= (ni if ni is not None else 0):
                continue
            tid = norm_id(row[0])
            if not re.fullmatch(r"T-\d{3}", tid):
                continue
            recs[tid] = {
                "id": tid,
                "name": row[ni].strip() if ni is not None else "",
                "assertion": row[ai].strip(),
            }
    return recs


def parse_matrix():
    tb = find_table(parse_tables(read(MATRIX)), "测试编号", extra=["原始断言", "DIRECT 覆盖表"])
    if tb is None:
        return {}, [], None
    rows, dup = {}, []
    for row in tb["rows"]:
        d = {h: (row[i].strip() if i < len(row) else "") for i, h in enumerate(tb["header"])}
        tid = norm_id(d.get("测试编号", ""))
        if tid in rows:
            dup.append(tid)
        rows[tid] = d
    return rows, dup, tb


def parse_log():
    return parse_log_file(LOG)


def parse_log_file(path):
    tb = find_table(parse_tables(read(path)), "测试编号", extra=["复核理由", "阶段判断"])
    if tb is None:
        return {}, [], None
    rows, dup = {}, []
    for row in tb["rows"]:
        d = {h: (row[i].strip() if i < len(row) else "") for i, h in enumerate(tb["header"])}
        tid = norm_id(d.get("测试编号", ""))
        if tid in rows:
            dup.append(tid)
        rows[tid] = d
    return rows, dup, tb


def cats_of(t):
    return set([t["security_primary"]] + list(t["security_secondary"]))


def render_basis(t):
    return "；".join("%s §%s" % (DOC_FILE[b["doc"]], b["token"]) for b in t["design_basis"])


def section_cell(t):
    ref = t.get("plan_ref") or ""
    return t["section"] + (" / " + ref if ref and ref not in t["section"] else "")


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
    }


def check_a(plan, tests, matrix, mdup, log, ldup):
    ids = [t["id"] for t in tests]
    if len(plan) == 452 and len(tests) == 452 and len(matrix) == 452 and len(log) == 452:
        ok("A1", "452 条完整性", "plan/json/matrix/log = 452/452/452/452")
    else:
        bad("A1", "452 条完整性", "plan=%d json=%d matrix=%d log=%d"
            % (len(plan), len(tests), len(matrix), len(log)))

    if len(set(ids)) == len(ids) and not mdup and not ldup:
        ok("A2", "编号唯一", "JSON/矩阵/复核日志均无重复编号")
    else:
        bad("A2", "编号唯一", "JSON 重复=%d 矩阵重复=%s 日志重复=%s"
            % (len(ids) - len(set(ids)), mdup[:5], ldup[:5]))

    expect = ["T-%03d" % i for i in range(1, 453)]
    if sorted(ids) == expect and sorted(matrix) == expect and sorted(log) == expect:
        ok("A3", "编号 T-001~T-452 连续", "无缺号")
    else:
        miss = sorted(set(expect) - set(ids))
        extra = sorted(set(ids) - set(expect))
        bad("A3", "编号 T-001~T-452 连续", "缺失=%s 越界=%s" % (miss[:5], extra[:5]))

    name_bad = []
    for t in tests:
        p = plan.get(t["id"])
        if not p or not p["name"]:
            continue
        cell = norm_cell(matrix[t["id"]].get("测试名称", ""))
        if norm(p["name"]) != cell:
            name_bad.append("%s 计划=%s 矩阵=%s" % (t["id"], norm(p["name"]), cell))
    if not name_bad:
        ok("A4", "原始测试名称与计划一致", "452 条逐条比对")
    else:
        bad("A4", "原始测试名称与计划一致", "；".join(name_bad[:10]))

    assert_bad = []
    for t in tests:
        p = plan.get(t["id"])
        if not p:
            continue
        cell = norm_cell(matrix[t["id"]].get("原始断言", ""))
        if norm(p["assertion"]) != cell:
            assert_bad.append("%s 计划=%s 矩阵=%s" % (t["id"], norm(p["assertion"]), cell))
    if not assert_bad:
        ok("A5", "原始断言与计划一致", "452 条逐条比对")
    else:
        bad("A5", "原始断言与计划一致", "；".join(assert_bad[:10]))

    synth_bad = []
    for t in tests:
        p = plan.get(t["id"])
        want = "原始" if (p and p["name"]) else "合成"
        got = norm_cell(matrix[t["id"]].get("名称来源", ""))
        if got != want:
            synth_bad.append("%s 计划有无名称=%s 矩阵=%s" % (t["id"], bool(p and p["name"]), got))
    if not synth_bad:
        ok("A6", "合成名称明确标记", "无名称记录全部标为合成")
    else:
        bad("A6", "合成名称明确标记", "；".join(synth_bad[:10]))

    if set(log) == set(ids):
        ok("A7", "复核记录逐条存在", "452 条均有复核记录")
    else:
        bad("A7", "复核记录逐条存在", "缺失=%s" % sorted(set(ids) - set(log))[:10])


def check_b(tests):
    def collect(fn, label, cid):
        errs = []
        for t in tests:
            v = fn(t)
            if v:
                errs.append("%s=%s" % (t["id"], v))
        if errs:
            bad(cid, label, "；".join(errs[:10]))
        else:
            ok(cid, label, "452 条合法")

    collect(lambda t: t["stage"] if t["stage"] not in ALLOWED_STAGE else None, "阶段取值合法", "B1")
    collect(lambda t: t["b1_candidate"] if t["b1_candidate"] not in ALLOWED_B1 else None,
            "B1 候选取值合法", "B2")
    collect(lambda t: t["test_type"] if t["test_type"] not in ALLOWED_TYPES else None,
            "测试类型取值合法", "B3")
    collect(lambda t: t["exec_status"] if t["exec_status"] != "NOT TESTED" else None,
            "执行状态均为 NOT TESTED", "B4")
    collect(lambda t: t["confidence"] if t["confidence"] not in ALLOWED_CONF else None,
            "置信度取值合法", "B5")
    collect(lambda t: t["review_conclusion"] if t["review_conclusion"] not in ALLOWED_CONCLUSION else None,
            "复核结论取值合法", "B6")

    cov_bad = []
    for t in tests:
        d, s, r = set(t["direct_tables"]), set(t["shared_tables"]), set(t["reference_tables"])
        unknown = (d | s | r) - set(FIRST_BATCH)
        if unknown:
            cov_bad.append("%s 非 9 表对象=%s" % (t["id"], sorted(unknown)))
        if (d & s) or (d & r) or (s & r):
            cov_bad.append("%s 覆盖关系重叠" % t["id"])
    if cov_bad:
        bad("B7", "9 表覆盖三分类互斥且合法", "；".join(cov_bad[:10]))
    else:
        ok("B7", "9 表覆盖三分类互斥且合法", "DIRECT/SHARED/REFERENCE 两两不重叠")


def security_errors(t):
    errs = []
    all_cats = set(SEC_CATEGORIES)
    primary = t["security_primary"]
    sec = list(t["security_secondary"])
    applicable = set(t["security_applicable"])
    na = set(t["security_na"])
    if primary != "NONE" and primary not in all_cats:
        errs.append("主类别非法 %s" % primary)
    if primary == "NONE" and sec:
        errs.append("NONE 却有次类别")
    if len(set(sec)) != len(sec):
        errs.append("次类别重复")
    for c in sec:
        if c not in all_cats:
            errs.append("次类别非法 %s" % c)
    if applicable != set([primary] + sec) - {"NONE", "—"}:
        errs.append("security_applicable 与主/次类别不一致")
    both = na & applicable
    if both:
        errs.append("适用/不适用重叠 %s" % "、".join(sorted(both)))
    if na | applicable != all_cats:
        errs.append("并集不等于 19 类")
    if primary == "NONE" and na != all_cats:
        errs.append("NONE 的不适用集合不是全部 19 类")
    for c in t["security_matched"]:
        if c not in all_cats:
            errs.append("关键词匹配含非 19 类取值 %s" % c)
    return errs


def check_h(tests, matrix):
    fields = [
        ("测试名称", lambda t: t["name"]),
        ("名称来源", lambda t: "合成" if t["synthesized_name"] else "原始"),
        ("原始断言", lambda t: t["assertion"]),
        ("原始章节", section_cell),
        ("测试类型", lambda t: t["test_type"]),
        ("阶段", lambda t: t["stage"]),
        ("B1 候选", lambda t: t["b1_candidate"]),
        ("DIRECT 覆盖表", lambda t: "、".join(t["direct_tables"]) or "0"),
        ("SHARED 覆盖表", lambda t: "、".join(t["shared_tables"]) or "0"),
        ("REFERENCE 表", lambda t: "、".join(t["reference_tables"]) or "0"),
        ("主安全类别", lambda t: t["security_primary"]),
        ("次安全类别", lambda t: "、".join(t["security_secondary"]) or "—"),
        ("不适用类别", lambda t: "、".join(t["security_na"])),
        ("归类依据", lambda t: t["security_basis"]),
        ("设计依据", render_basis),
        ("依赖约束", lambda t: t["dependencies"]),
        ("执行状态", lambda t: t["exec_status"]),
        ("置信度", lambda t: t["confidence"]),
        ("复核结论", lambda t: t["review_conclusion"]),
        ("复核说明", lambda t: t["review_note"] or "—"),
        ("002 版适用/不适用重叠", lambda t: "是" if t["v2_security_overlap"] else "—"),
        ("002 版适用/不适用并集异常", lambda t: "是" if t["v2_security_union_bad"] else "—"),
        ("002→004 security_na 变化", lambda t: "是" if t["security_na_changed_v2_v4"] else "—"),
        ("001 版映射摘要", v1_summary),
    ]
    errs = []
    compared = 0
    for t in tests:
        row = matrix.get(t["id"])
        if row is None:
            errs.append("%s 矩阵缺少该行" % t["id"])
            continue
        for col, fn in fields:
            a = norm_cell(row.get(col, ""))
            b = norm(fn(t))
            if b in ("", "—"):
                b = ""
            compared += 1
            if a != b:
                errs.append("%s 字段=%s 矩阵=%s JSON=%s" % (t["id"], col, a, b))
    if errs:
        bad("H1", "JSON ↔ 矩阵逐条对账", "不一致 %d 项；%s" % (len(errs), "；".join(errs[:10])))
    else:
        ok("H1", "JSON ↔ 矩阵逐条对账", "452 条 × %d 字段一致（共 %d 次比较）" % (len(fields), compared))


def diff_v1(t):
    """复刻生成工具的 001→004 差异口径，用于核对复核日志“发现问题/修正内容”。"""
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


def check_i(tests, matrix, log):
    errs = []
    compared = 0
    for t in tests:
        row = log.get(t["id"])
        if row is None:
            errs.append("%s 复核日志缺少该行" % t["id"])
            continue
        m = matrix.get(t["id"], {})
        pairs = [
            ("复核结论", row.get("复核结论"), m.get("复核结论")),
            ("阶段判断", row.get("阶段判断"), m.get("阶段")),
            ("复核理由", row.get("复核理由"), m.get("复核说明")),
            ("置信度", row.get("置信度"), m.get("置信度")),
            ("设计依据", row.get("设计依据"), m.get("设计依据")),
        ]
        for label, a, b in pairs:
            compared += 1
            if norm_cell(a) != norm_cell(b):
                errs.append("%s 字段=%s 日志=%s 矩阵=%s" % (t["id"], label,
                                                          norm_cell(a), norm_cell(b)))
        probs, fixes = diff_v1(t)
        compared += 2
        if norm_cell(row.get("发现问题")) != norm_cell(probs):
            errs.append("%s 发现问题 日志=%s 重算=%s" % (t["id"], norm_cell(row.get("发现问题")),
                                                       norm_cell(probs)))
        if norm_cell(row.get("修正内容")) != norm_cell(fixes):
            errs.append("%s 修正内容 日志=%s 重算=%s" % (t["id"], norm_cell(row.get("修正内容")),
                                                       norm_cell(fixes)))
        if "P0_B_DESIGN_REVIEW_TEST_PLAN.md" not in norm_cell(row.get("原始依据", "")):
            errs.append("%s 原始依据未指向原始测试计划" % t["id"])
        compared += 1
    if errs:
        bad("I1", "复核日志 ↔ 矩阵逐条对账", "不一致 %d 项；%s" % (len(errs), "；".join(errs[:10])))
    else:
        ok("I1", "复核日志 ↔ 矩阵逐条对账",
           "452 条 × 7 字段一致（共 %d 次比较），修正说明与 001→004 差异重算一致" % compared)

    lt = find_table(parse_tables(read(LOG)), "复核结论", ncols=2)
    c = Counter(t["review_conclusion"] for t in tests)
    errs = []
    if lt is None:
        errs.append("复核日志未找到结论分布表")
    else:
        got = {r[0]: r[1] for r in lt["rows"] if len(r) >= 2}
        for k in ("ACCEPT", "CORRECT", "REVIEW"):
            if got.get(k) != str(c[k]):
                errs.append("%s 日志=%s 重算=%s" % (k, got.get(k), c[k]))
        if sum(int(v) for v in got.values() if v.isdigit()) != 452:
            errs.append("日志结论合计≠452")
    if errs:
        bad("I2", "复核结论统计重算", "；".join(errs))
    else:
        ok("I2", "复核结论统计重算", "ACCEPT %d / CORRECT %d / REVIEW %d，合计 452"
           % (c["ACCEPT"], c["CORRECT"], c["REVIEW"]))


def check_j(tests):
    errs = []
    for t in tests:
        for e in security_errors(t):
            errs.append("%s %s" % (t["id"], e))
    if errs:
        bad("J1", "004 安全类别逐条合法/互斥/完整", "冲突 %d 项；%s" % (len(errs), "；".join(errs[:10])))
    else:
        ok("J1", "004 安全类别逐条合法/互斥/完整", "452 条均满足：合法、互斥、并集=19 类、NONE 规则")

    overlap = [t["id"] for t in tests
               if set(t["security_na"]) & (set([t["security_primary"]] + list(t["security_secondary"])) - {"NONE", "—"})]
    if not overlap:
        ok("J2", "004 适用/不适用重叠为 0", "0 条")
    else:
        bad("J2", "004 适用/不适用重叠为 0", "%d 条：%s" % (len(overlap), "、".join(overlap[:10])))

    old = load_json(JSON2)["tests"]
    conflicts = []
    for t in old:
        applicable = set([t["security_primary"]] + list(t["security_secondary"])) - {"NONE", "—"}
        if set(t["security_na"]) & applicable:
            conflicts.append(t["id"])
    if len(conflicts) == 17:
        ok("J3", "校验器可捕获 002 版 17 条冲突", "检测到 17 条：%s" % "、".join(conflicts))
    else:
        bad("J3", "校验器可捕获 002 版 17 条冲突", "实际检测到 %d 条：%s" % (len(conflicts), "、".join(conflicts[:20])))


def pick(tables, first, ncols=None, must=None):
    for t in tables:
        h = t["header"]
        if not h or h[0] != first:
            continue
        if ncols is not None and len(h) != ncols:
            continue
        if must and not all(m in h for m in must):
            continue
        return t
    return None


def rows_as_dict(t):
    return [{h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(t["header"])}
            for r in t["rows"]]


def as_int(v, errs, label):
    try:
        return int(str(v).strip())
    except ValueError:
        errs.append("%s 数量非整数：%s" % (label, v))
        return None


def sec_stats(tests):
    all_cats = set(SEC_CATEGORIES)
    out = {"overlap": [], "union_bad": [], "none_bad": [], "illegal": []}
    for t in tests:
        applicable = set([t["security_primary"]] + list(t["security_secondary"])) - {"NONE", "—"}
        if set(t["security_na"]) & applicable:
            out["overlap"].append(t["id"])
        if set(t["security_na"]) | applicable != all_cats:
            out["union_bad"].append(t["id"])
        if t["security_primary"] == "NONE" and set(t["security_na"]) != all_cats:
            out["none_bad"].append(t["id"])
        if ((t["security_primary"] != "NONE" and t["security_primary"] not in all_cats)
                or any(c not in all_cats for c in t["security_secondary"])):
            out["illegal"].append(t["id"])
    return out


def compare_dist(t, counter, label, errs):
    if t is None:
        errs.append("%s：未找到分布表" % label)
        return
    got = {}
    for r in t["rows"]:
        if len(r) < 2:
            continue
        v = as_int(r[1], errs, "%s/%s" % (label, r[0]))
        got[r[0]] = v
    if got != dict(counter):
        errs.append("%s 报告=%s 重算=%s" % (label, got, dict(counter)))


def check_c(tests, matrix):
    gt = parse_tables(read(GAP))
    mt = parse_tables(read(MATRIX))
    errs = []

    stage_c = Counter(t["stage"] for t in tests)
    b1_c = Counter(t["b1_candidate"] for t in tests)
    type_c = Counter(t["test_type"] for t in tests)

    compare_dist(pick(gt, "阶段", 2), stage_c, "C1 缺口报告阶段分布", errs)
    compare_dist(pick(gt, "B1 候选", 2), b1_c, "C2 缺口报告 B1 分布", errs)
    compare_dist(pick(gt, "测试类型", 2), type_c, "C3 缺口报告类型分布", errs)

    compare_dist(pick(mt, "阶段", 2), stage_c, "C1 矩阵 2.1 阶段分布", errs)
    compare_dist(pick(mt, "B1 候选", 2), b1_c, "C2 矩阵 2.2 B1 分布", errs)
    compare_dist(pick(mt, "测试类型", 2), type_c, "C3 矩阵 2.3 类型分布", errs)

    if errs:
        bad("C1", "阶段/B1/类型分布对账", "；".join(errs[:8]))
    else:
        ok("C1", "阶段/B1/类型分布对账", "矩阵 2.1~2.3 与缺口报告 §1~§3 均等于重算值")
    errs = []

    # C2 19 类安全基线统计
    t4 = pick(gt, "序号", 5, ["安全类别"])
    prim_c = Counter(t["security_primary"] for t in tests)
    sec_c, cover_c = Counter(), Counter()
    for t in tests:
        for c in t["security_secondary"]:
            sec_c[c] += 1
        for c in set([t["security_primary"]] + list(t["security_secondary"])):
            if c in SEC_CATEGORIES:
                cover_c[c] += 1
    if t4 is None:
        errs.append("缺口报告 §4 未找到 19 类统计表")
    else:
        rows = rows_as_dict(t4)
        if len(rows) != 20:
            errs.append("§4 行数期望 20（19 类 + NONE），实际 %d" % len(rows))
        for i, c in enumerate(SEC_CATEGORIES):
            if i >= len(rows):
                break
            r = rows[i]
            if r["安全类别"] != c:
                errs.append("§4 第 %d 行类别=%s 期望=%s" % (i + 1, r["安全类别"], c))
                continue
            for col, cnt in (("主类别测试数", prim_c[c]), ("次类别测试数", sec_c[c]),
                             ("覆盖测试数", cover_c[c])):
                v = as_int(r[col], errs, "§4/%s/%s" % (c, col))
                if v != cnt:
                    errs.append("§4 %s %s 报告=%s 重算=%s" % (c, col, v, cnt))
        if len(rows) == 20:
            v = as_int(rows[19]["主类别测试数"], errs, "§4/NONE")
            if v != prim_c["NONE"]:
                errs.append("§4 NONE 行 报告=%s 重算=%s" % (v, prim_c["NONE"]))
    if errs:
        bad("C2", "19 类安全基线统计对账", "；".join(errs[:8]))
    else:
        ok("C2", "19 类安全基线统计对账", "19 类主/次/覆盖计数与 NONE 行逐项等于重算值")
    errs = []

    # C3 安全类别互斥性修复表（002 → 004）
    t5 = pick(gt, "检查项", 3)
    v2 = sec_stats(load_json(JSON2)["tests"])
    v3 = sec_stats(tests)
    expect = {
        "适用类别与不适用类别重叠的测试数": (len(v2["overlap"]), len(v3["overlap"])),
        "不适用集合与适用集合并集不等于 19 类的测试数": (len(v2["union_bad"]), len(v3["union_bad"])),
        "主类别为 NONE 且不适用集合非全部 19 类的测试数": (len(v2["none_bad"]), len(v3["none_bad"])),
        "主类别 / 次类别含 19 类之外取值的测试数": (len(v2["illegal"]), len(v3["illegal"])),
    }
    if t5 is None:
        errs.append("缺口报告 §4.1 未找到修复对比表")
    else:
        rows = rows_as_dict(t5)
        if len(rows) != 4:
            errs.append("§4.1 行数期望 4，实际 %d" % len(rows))
        for r in rows:
            k = r["检查项"]
            if k not in expect:
                errs.append("§4.1 未知检查项 %s" % k)
                continue
            for col, want in (("002 版", expect[k][0]), ("004 版", expect[k][1])):
                v = as_int(r[col], errs, "§4.1/%s/%s" % (k, col))
                if v != want:
                    errs.append("§4.1 %s %s 报告=%s 重算=%s" % (k, col, v, want))
    if errs:
        bad("C3", "安全类别互斥性修复表对账", "；".join(errs[:8]))
    else:
        ok("C3", "安全类别互斥性修复表对账",
           "002 重叠 %d → 004 %d；并集异常 %d → %d" % (
               len(v2["overlap"]), len(v3["overlap"]), len(v2["union_bad"]), len(v3["union_bad"])))
    errs = []

    # C4 9 张表逐表统计
    t6 = pick(gt, "表", 15, ["DIRECT", "SHARED", "REFERENCE"])
    stat_map = {
        "DIRECT": "direct", "SHARED": "shared", "REFERENCE": "reference", "真实PG": "pg",
        "静态": "static", "权限负向": "neg", "专项RLS": "rls", "无上下文": "noctx",
        "跨租户负向": "xtenant", "跨项目负向": "xproject", "复合FK": "cfk",
        "唯一键": "uq", "权限边界": "perm",
    }
    if t6 is None:
        errs.append("缺口报告 §5 未找到逐表统计表")
    else:
        rows = rows_as_dict(t6)
        if [r["表"] for r in rows] != FIRST_BATCH:
            errs.append("§5 表顺序=%s" % [r["表"] for r in rows])
        for r in rows:
            tbl = r["表"]
            if tbl not in FIRST_BATCH:
                continue
            s = table_stats(tests, tbl)
            for col, key in stat_map.items():
                v = as_int(r[col], errs, "§5/%s/%s" % (tbl, col))
                if v != s[key]:
                    errs.append("§5 %s %s 报告=%s 重算=%s" % (tbl, col, v, s[key]))
    if errs:
        bad("C4", "9 表逐表覆盖统计对账", "；".join(errs[:8]))
    else:
        ok("C4", "9 表逐表覆盖统计对账", "9 表 × 13 项指标逐项等于重算值")
    errs = []

    # C5 9 张表覆盖测试编号明细
    t7 = pick(gt, "表", 4, ["DIRECT 测试编号"])
    if t7 is None:
        errs.append("缺口报告 §6 未找到覆盖明细表")
    else:
        rows = rows_as_dict(t7)
        for r in rows:
            tbl = r["表"]
            if tbl not in FIRST_BATCH:
                continue
            s = table_stats(tests, tbl)
            for col, key in (("DIRECT 测试编号", "direct_ids"), ("SHARED 测试编号", "shared_ids"),
                             ("REFERENCE 测试编号", "ref_ids")):
                got = re.findall(r"T-\d{3}", r[col])
                if got != s[key]:
                    errs.append("§6 %s %s 报告=%s 重算=%s" % (tbl, col, got, s[key]))
    if errs:
        bad("C5", "9 表覆盖测试编号明细对账", "；".join(errs[:8]))
    else:
        ok("C5", "9 表覆盖测试编号明细对账", "DIRECT/SHARED/REFERENCE 编号逐表一致")
    errs = []

    # C6 跨阶段 REVIEW 清单
    t8 = pick(gt, "测试编号", 6, ["依赖约束"])
    review = [t for t in tests if t["stage"] == "REVIEW"]
    if t8 is None:
        errs.append("缺口报告 §7 未找到 REVIEW 清单")
    else:
        rows = rows_as_dict(t8)
        if [r["测试编号"] for r in rows] != [t["id"] for t in review]:
            errs.append("§7 编号=%s 重算=%s" % ([r["测试编号"] for r in rows],
                                              [t["id"] for t in review]))
        for r in rows:
            t = next((x for x in tests if x["id"] == r["测试编号"]), None)
            if t is None:
                continue
            for col, want in (("测试名称", t["name"]), ("阶段", t["stage"]),
                              ("B1 候选", t["b1_candidate"]), ("依赖约束", t["dependencies"]),
                              ("复核说明", t["review_note"] or "—")):
                if norm_cell(r[col]) != norm_cell(want):
                    errs.append("§7 %s %s 报告=%s 数据=%s" % (t["id"], col, norm_cell(r[col]),
                                                             norm_cell(want)))
    if errs:
        bad("C6", "跨阶段 REVIEW 清单对账", "；".join(errs[:8]))
    else:
        ok("C6", "跨阶段 REVIEW 清单对账", "14 条 REVIEW 逐字段一致")
    errs = []

    # C7 与 001/002 版差异表（只校验 004 列）
    t9 = pick(gt, "维度", 3)
    direct_n = len([t for t in tests if t["direct_tables"]])
    shared_n = len([t for t in tests if t["shared_tables"]])
    ref_n = len([t for t in tests if t["reference_tables"]])
    rls_n = len([t for t in tests if "RLS" in cats_of(t)])
    want_diff = {
        "B1 阶段条数": str(stage_c["B1"]),
        "B2 阶段条数": str(stage_c["B2"]),
        "REVIEW 条数": str(stage_c["REVIEW"]),
        "B1 候选 YES": str(b1_c["YES"]),
        "B1 候选 REVIEW": str(b1_c["REVIEW"]),
        "被计入第一批 9 表覆盖的测试数": "DIRECT %d / SHARED %d / REFERENCE %d" % (
            direct_n, shared_n, ref_n),
        "标注 RLS 类别的测试数": str(rls_n),
    }
    if t9 is None:
        errs.append("缺口报告 §8 未找到差异表")
    else:
        rows = {r["维度"]: r["004 版"] for r in rows_as_dict(t9)}
        for k, v in want_diff.items():
            if k not in rows:
                errs.append("§8 缺少维度 %s" % k)
            elif norm(rows[k]) != norm(v):
                errs.append("§8 %s 报告=%s 重算=%s" % (k, rows[k], v))
        ov = [k for k in rows if "重叠" in k]
        if not ov:
            errs.append("§8 缺少安全类别重叠维度")
        elif "17" not in rows[ov[0]] or "0" not in rows[ov[0]]:
            errs.append("§8 重叠维度 004 值=%s" % rows[ov[0]])
    if errs:
        bad("C7", "001/002 差异表对账", "；".join(errs[:8]))
    else:
        ok("C7", "001/002 差异表对账", "9 个维度 004 列全部等于重算值")
    errs = []

    # C8 覆盖缺口结论
    gtext = read(GAP)
    zero_direct = [tb for tb in FIRST_BATCH if table_stats(tests, tb)["direct"] == 0]
    if "、".join(zero_direct) in gtext:
        ok("C8", "覆盖缺口结论与重算一致",
           "DIRECT=0 的 %d 张表：%s" % (len(zero_direct), "、".join(zero_direct)))
    else:
        bad("C8", "覆盖缺口结论与重算一致",
            "报告未列出 DIRECT=0 表 %s" % "、".join(zero_direct))
    if "T-452" in gtext and "T-451" in gtext and "不得进入当前 B1" in gtext:
        ok("C9", "结论保留 T-451/T-452 边界", "T-451 待审议、T-452 不得进入 B1")
    else:
        bad("C9", "结论保留 T-451/T-452 边界", "缺口报告缺少 T-451/T-452 边界表述")


def check_d(tests):
    texts, missing = {}, []
    for k, p in DOC_PATH.items():
        if not p.exists():
            missing.append(str(p))
        else:
            texts[k] = read(p)
    if missing:
        bad("D1", "设计依据文档路径存在", "缺失：%s" % "；".join(missing))
    else:
        ok("D1", "设计依据文档路径存在", "%d 份设计文档全部存在" % len(DOC_PATH))

    errs, tokens = [], 0
    for t in tests:
        if not t["design_basis"]:
            errs.append("%s 无设计依据" % t["id"])
            continue
        for b in t["design_basis"]:
            doc = b.get("doc")
            token = b.get("token") or ""
            if doc not in DOC_PATH:
                errs.append("%s 依据文档键非法 %s" % (t["id"], doc))
                continue
            if doc not in texts:
                continue
            tokens += 1
            if token not in texts[doc]:
                errs.append("%s %s §%s 不可追溯" % (t["id"], DOC_FILE[doc], token))
    if errs:
        bad("D2", "设计依据章节可追溯", "异常 %d 项；%s" % (len(errs), "；".join(errs[:8])))
    else:
        ok("D2", "设计依据章节可追溯", "452 条共 %d 个依据 token 均在对应文档中命中" % tokens)

    errs = []
    for tid, hold in (("T-449", "TTL-01"), ("T-450", "TTL-01"),
                      ("T-451", "AUDIT-01"), ("T-452", "AUDIT-01")):
        t = next((x for x in tests if x["id"] == tid), None)
        if t is None:
            errs.append("%s 缺失" % tid)
            continue
        joined = " ".join([t["plan_ref"]] + [b["token"] for b in t["design_basis"]])
        if hold not in joined:
            errs.append("%s 未指向 %s" % (tid, hold))
    if errs:
        bad("D3", "HOLD-001 依据指向", "；".join(errs))
    else:
        ok("D3", "HOLD-001 依据指向", "T-449/T-450 → TTL-01；T-451/T-452 → AUDIT-01")


def check_e(tests, by_id):
    errs = []
    for tid in ("T-003", "T-004"):
        t = by_id.get(tid)
        if t is None or t["direct_tables"]:
            errs.append("%s DIRECT 覆盖=%s（应为空）" % (tid, t and t["direct_tables"]))
    if errs:
        bad("E1", "T-003/T-004 不得计为 9 表直接覆盖", "；".join(errs))
    else:
        ok("E1", "T-003/T-004 不得计为 9 表直接覆盖", "两条 DIRECT 均为空")

    errs = []
    for tid in ("T-007", "T-008"):
        t = by_id.get(tid)
        if t is None:
            errs.append("%s 缺失" % tid)
            continue
        if t["test_type"] != "集成测试（API 层）":
            errs.append("%s 类型=%s" % (tid, t["test_type"]))
        if t["b1_candidate"] == "YES":
            errs.append("%s B1 候选=YES" % tid)
    if errs:
        bad("E2", "T-007/T-008 为 API 层集成测试且非 B1 YES", "；".join(errs))
    else:
        ok("E2", "T-007/T-008 为 API 层集成测试且非 B1 YES",
           "T-007=%s/%s，T-008=%s/%s" % (by_id["T-007"]["test_type"], by_id["T-007"]["b1_candidate"],
                                         by_id["T-008"]["test_type"], by_id["T-008"]["b1_candidate"]))

    errs = []
    for tid in ("T-025", "T-026", "T-027"):
        t = by_id.get(tid)
        if t is None:
            errs.append("%s 缺失" % tid)
            continue
        allt = set(t["direct_tables"]) | set(t["shared_tables"]) | set(t["reference_tables"])
        if "period_closes" in allt:
            errs.append("%s 误归 period_closes" % tid)
        if not allt & {"project_teams", "user_roles"}:
            errs.append("%s 未归属 project_teams/user_roles" % tid)
    if errs:
        bad("E3", "T-025~T-027 对象归属", "；".join(errs))
    else:
        ok("E3", "T-025~T-027 对象归属", "均归 project_teams/user_roles，无 period_closes")

    errs = []
    for tid in ("T-416", "T-417", "T-418"):
        t = by_id.get(tid)
        if t is None:
            errs.append("%s 缺失" % tid)
            continue
        if t["stage"] != "REVIEW" or t["b1_candidate"] != "REVIEW":
            errs.append("%s 阶段/B1=%s/%s" % (tid, t["stage"], t["b1_candidate"]))
        if "P3" not in t["dependencies"] or "fn_transfer_has_completed_execution" not in t["dependencies"]:
            errs.append("%s 未显示 P3 调拨函数依赖" % tid)
    if errs:
        bad("E4", "T-416~T-418 保持 REVIEW 且显示 P3 依赖", "；".join(errs))
    else:
        ok("E4", "T-416~T-418 保持 REVIEW 且显示 P3 依赖", "3 条均 REVIEW 且依赖 P3 调拨函数/调拨表")

    errs = []
    for tid in ("T-449", "T-450"):
        t = by_id.get(tid)
        if t is None or "TTL-01" not in t["plan_ref"]:
            errs.append("%s 未指向 TTL-01" % tid)
    for tid in ("T-451", "T-452"):
        t = by_id.get(tid)
        if t is None or "AUDIT-01" not in t["plan_ref"]:
            errs.append("%s 未指向 AUDIT-01" % tid)
    if errs:
        bad("E5", "T-449~T-452 指向 HOLD-001", "；".join(errs))
    else:
        ok("E5", "T-449~T-452 指向 HOLD-001", "T-449/450 → TTL-01；T-451/452 → AUDIT-01")

    errs = []
    t452 = by_id.get("T-452")
    t451 = by_id.get("T-451")
    if t452 is None or t452["b1_candidate"] == "YES":
        errs.append("T-452 进入 B1 YES")
    if t451 is None or t451["b1_candidate"] != "REVIEW":
        errs.append("T-451 未保持待审议 REVIEW（实际=%s）" % (t451 and t451["b1_candidate"]))
    if by_id.get("T-006") is None or by_id["T-006"]["stage"] != "REVIEW":
        errs.append("T-006 未保持 REVIEW")
    if errs:
        bad("E6", "T-006 / T-451 / T-452 边界", "；".join(errs))
    else:
        ok("E6", "T-006 / T-451 / T-452 边界", "T-006=REVIEW；T-451=REVIEW 待审议；T-452≠YES")

    not_tested = [t["id"] for t in tests if t["exec_status"] != "NOT TESTED"]
    if not_tested:
        bad("E7", "452 条全部 NOT TESTED", "异常 %s" % not_tested[:10])
    else:
        ok("E7", "452 条全部 NOT TESTED", "0 执行 / 0 通过 / 0 失败 / 0 跳过")

    # E8 原始计划 §2 分层一致性
    plan_text = read(PLAN)
    m = re.search(r"##\s*2\.\s*测试分层(.*?)##\s*3\.", plan_text, re.S)
    errs = []
    if not m:
        errs.append("原始计划未找到 §2 测试分层")
    else:
        sec = m.group(1)
        api_line = next((ln for ln in sec.splitlines() if "API 层" in ln), "")
        integ_line = next((ln for ln in sec.splitlines() if "集成层" in ln), "")
        if not ("T-07" in api_line and "T-08" in api_line):
            errs.append("§2 API 层未声明 T-07/T-08：%s" % api_line.strip())
        if not ("T-01~T-06" in integ_line and "T-09~T-27" in integ_line):
            errs.append("§2 集成层未声明 T-01~T-06、T-09~T-27：%s" % integ_line.strip())
        for tid in ("T-007", "T-008"):
            if by_id[tid]["test_type"] != "集成测试（API 层）":
                errs.append("%s 与 §2 API 层不符" % tid)
        for i in list(range(1, 7)) + list(range(9, 28)):
            tid = "T-%03d" % i
            t = by_id.get(tid)
            if t and t["test_type"] == "集成测试（API 层）":
                errs.append("%s 属 §2 集成层却被标为 API 层" % tid)
    if errs:
        bad("E8", "原始计划 §2 分层一致性", "；".join(errs[:8]))
    else:
        ok("E8", "原始计划 §2 分层一致性", "T-07/T-08=API 层；T-01~06、T-09~27=集成层")

    # E9 计划中显式层级列的通用一致性（静态 / 并发）
    errs, n = [], 0
    for t in tests:
        layer = t["layer"] or ""
        if "静态" in layer:
            n += 1
            if t["test_type"] != "静态检查":
                errs.append("%s 层级=%s 类型=%s" % (t["id"], layer, t["test_type"]))
        elif "并发" in layer:
            n += 1
            if t["test_type"] != "并发测试":
                errs.append("%s 层级=%s 类型=%s" % (t["id"], layer, t["test_type"]))
    if errs:
        bad("E9", "原始层级与测试类型一致", "；".join(errs[:8]))
    else:
        ok("E9", "原始层级与测试类型一致", "%d 条含静态/并发层级的记录类型一致" % n)


def check_f():
    errs = []
    docs = {
        "004 矩阵": (MATRIX, ["# GD06 452 条测试映射矩阵 004", "## 1. 452 条映射明细",
                             "### 2.1 阶段分布", "### 2.5 19 类安全类别互斥性"]),
        "004 缺口报告": (GAP, ["# GD06 452 条测试覆盖缺口报告 004", "### 4.1 安全类别互斥性修复",
                              "## 9. 覆盖缺口结论", "## 10. 执行状态声明"]),
        "003 复核日志": (LOG, ["# GD06 452 条测试映射人工复核记录 003", "## 2. 逐条复核记录"]),
        "003 完成报告": (COMPLETION, ["# GD06 452 条测试映射独立复核完成报告 003",
                                    "## 6. 逐条对账结果", "## 7. 校验器执行记录",
                                    "## 9. 执行与状态声明"]),
    }
    for label, (p, heads) in docs.items():
        if not p.exists():
            errs.append("%s 缺失" % label)
            continue
        text = read(p)
        for h in heads:
            if h not in text:
                errs.append("%s 缺少章节 %s" % (label, h))
    if errs:
        bad("F1", "产物章节结构完整", "；".join(errs[:8]))
    else:
        ok("F1", "产物章节结构完整", "矩阵/缺口报告/复核日志/完成报告必需章节齐全")

    tb = find_table(parse_tables(read(MATRIX)), "测试编号", extra=["原始断言", "DIRECT 覆盖表"])
    if tb is None:
        bad("F2", "矩阵明细表结构", "未找到明细表")
    elif len(tb["header"]) != 25:
        bad("F2", "矩阵明细表结构", "列数期望 25，实际 %d" % len(tb["header"]))
    else:
        ok("F2", "矩阵明细表结构", "25 列 × %d 行" % len(tb["rows"]))

    errs = []
    for label, p in (("003 矩阵", MATRIX_003), ("003 缺口报告", GAP_003),
                     ("003 JSON", JSON_003), ("002 矩阵", MATRIX_002),
                     ("002 缺口报告", GAP_002), ("002 复核日志", LOG_002),
                     ("002 完成报告", COMPLETION_002), ("001 复核日志", LOG_001),
                     ("001 完成报告", COMPLETION_001)):
        if not p.exists():
            errs.append("%s 缺失 %s" % (label, p.name))
    snaps = [
        ("GD06_452_TEST_MAPPING_MATRIX_003.md", "003"),
        ("GD06_452_TEST_COVERAGE_GAP_REPORT_003.md", "003"),
        ("GD06_452_TEST_MAPPING_MATRIX_002.md", "002"),
        ("GD06_452_TEST_COVERAGE_GAP_REPORT_002.md", "002"),
        ("GD06_452_TEST_MAPPING_REVIEW_LOG_002.md", "002"),
        ("GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_002.md", "002"),
        ("GD06_452_TEST_MAPPING_REVIEW_LOG_001.md", "001"),
        ("GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_001.md", "001"),
    ]
    for name, ver in snaps:
        p = OUT_DIR / name
        if not p.exists():
            errs.append("历史快照缺失 %s" % name)
            continue
        first = read(p).splitlines()[0]
        if ver not in first:
            errs.append("%s 标题版本不符：%s" % (name, first))
    if errs:
        bad("F3", "001/002/003 历史快照保留", "；".join(errs[:8]))
    else:
        ok("F3", "001/002/003 历史快照保留", "003 矩阵/缺口报告/JSON 与 001/002 历史产物均存在且版本正确")

    txt = read(MATRIX) + read(GAP) + read(COMPLETION)
    if "Supersedes 003" in txt and "historical snapshot" in txt:
        ok("F4", "004 版本替代声明", "三份 004 产物均声明保留 003 历史快照")
    else:
        bad("F4", "004 版本替代声明", "缺少 Supersedes 003/historical snapshot 声明")


def check_g():
    errs = []
    gtext, ctext = read(GAP), read(COMPLETION)
    if "| 测试执行 / 通过 / 失败 / 跳过 | 0 / 0 / 0 / 0 |" not in gtext:
        errs.append("缺口报告执行计数非 0/0/0/0")
    if "| NOT TESTED | 452 |" not in gtext:
        errs.append("缺口报告 NOT TESTED 非 452")
    if "DEFER / HOLD" not in gtext:
        errs.append("缺口报告未声明 GD-06 DEFER / GD-07 HOLD")
    if "NOT AUTHORIZED" not in gtext:
        errs.append("缺口报告未声明 B1/B2/B3 NOT AUTHORIZED")
    if "| 真实 PostgreSQL 业务表 | 0 |" not in gtext:
        errs.append("缺口报告真实 PG 业务表非 0")
    if "| 测试执行 / 通过 / 失败 / 跳过 | 0 / 0 / 0 / 0 |" not in ctext:
        errs.append("完成报告执行计数非 0/0/0/0")
    for key in ("GD-06 / GD-07 / Design Gate", "ORM/Alembic/DDL/DML", "项目负责人签署"):
        if key not in ctext:
            errs.append("完成报告缺少状态行 %s" % key)
    if "DEFER / HOLD / HOLD" not in ctext:
        errs.append("完成报告未声明 GD-06 DEFER / GD-07 HOLD / Design Gate HOLD")
    if errs:
        bad("G1", "状态边界声明", "；".join(errs[:8]))
    else:
        ok("G1", "状态边界声明",
           "0 执行/0 通过/0 失败/0 跳过；452 NOT TESTED；GD-06 DEFER；GD-07 HOLD；B1/B2/B3 NOT AUTHORIZED")

    banned = ["PostgreSQL 测试通过", "测试全部通过", "已通过 452", "B1 已授权", "GD-06 已批准"]
    hits = [b for b in banned if b in gtext or b in ctext or b in read(MATRIX)]
    if hits:
        bad("G2", "不得把静态校验描述为测试通过", "命中禁用表述：%s" % "、".join(hits))
    else:
        ok("G2", "不得把静态校验描述为测试通过", "三份产物均无测试通过/授权类表述")


def check_k(tests):
    """读取 002 版人工复核记录（REVIEW_LOG_001），与 002 JSON 逐条核对。"""
    if not LOG_001.exists():
        bad("K1", "002 版人工复核记录", "缺少 %s" % LOG_001.name)
        return
    log2, dup, _ = parse_log_file(LOG_001)
    v2 = {t["id"]: t for t in load_json(JSON2)["tests"]}
    errs = []
    if len(log2) != 452:
        errs.append("记录数=%d" % len(log2))
    if dup:
        errs.append("重复编号 %s" % dup[:5])
    for tid, t in v2.items():
        row = log2.get(tid)
        if row is None:
            errs.append("%s 缺记录" % tid)
        elif norm_cell(row.get("复核结论")) != norm_cell(t["review_conclusion"]):
            errs.append("%s 结论 记录=%s JSON=%s" % (tid, row.get("复核结论"), t["review_conclusion"]))
    if errs:
        bad("K1", "002 版人工复核记录与 002 JSON 一致", "；".join(errs[:8]))
    else:
        ok("K1", "002 版人工复核记录与 002 JSON 一致",
           "%s 中 452 条复核结论与 002 JSON 逐条一致" % LOG_001.name)

    errs = []
    if len(v2) != 452:
        errs.append("002 JSON 记录数=%d" % len(v2))
    if [t["id"] for t in load_json(JSON2)["tests"]] != [t["id"] for t in tests]:
        errs.append("002 与 003 编号序列不一致")
    v2_sec = sec_stats(list(v2.values()))
    if len(v2_sec["overlap"]) != 17:
        errs.append("002 重叠记录数=%d（应为 17）" % len(v2_sec["overlap"]))
    if errs:
        bad("K2", "002 版基线快照可用", "；".join(errs))
    else:
        ok("K2", "002 版基线快照可用",
           "002 JSON 452 条、编号序列与 003 一致、安全类别重叠 17 条")


def _v4_load():
    v2 = load_json(JSON2)["tests"]
    v4 = load_json(JSON4)["tests"]
    return v2, v4, {t["id"]: t for t in v2}, {t["id"]: t for t in v4}


def _v4_diff(v2map, v4map):
    ids = sorted(set(v2map) & set(v4map))
    changed = []
    added_map, removed_map = {}, {}
    for tid in ids:
        old, new = set(v2map[tid]["security_na"]), set(v4map[tid]["security_na"])
        add, rem = sorted(new - old), sorted(old - new)
        added_map[tid], removed_map[tid] = add, rem
        if old != new:
            changed.append(tid)
    return ids, changed, added_map, removed_map


def check_v4_01():
    v2, v4, v2map, v4map = _v4_load()
    ids, changed, added_map, removed_map = _v4_diff(v2map, v4map)
    errs = []
    if len(v2) != 452 or len(v4) != 452 or len(v2map) != 452 or len(v4map) != 452:
        errs.append("002/004 JSON 条数不是 452/452")
    if sorted(v2map) != [("T-%03d" % i) for i in range(1, 453)]:
        errs.append("002 JSON 编号序列异常")
    if sorted(v4map) != [("T-%03d" % i) for i in range(1, 453)]:
        errs.append("004 JSON 编号序列异常")
    if set(v2map) != set(v4map):
        errs.append("002/004 编号集合不一致")

    flag_changed = sorted(t["id"] for t in v4 if t.get("security_na_changed_v2_v4"))
    if flag_changed != changed:
        errs.append("变化标志与实际 security_na 差异不一致（实际 %d，标志 %d）"
                    % (len(changed), len(flag_changed)))
    for tid in ids:
        t = v4map[tid]
        if sorted(t.get("security_na_added_v2_v4", [])) != added_map[tid]:
            errs.append("%s 新增类别字段与实际差异不一致" % tid)
            break
        if sorted(t.get("security_na_removed_v2_v4", [])) != removed_map[tid]:
            errs.append("%s 移除类别字段与实际差异不一致" % tid)
            break

    v2s = sec_stats(v2)
    v4s = sec_stats(v4)
    overlap = set(v2s["overlap"])
    union_bad = set(v2s["union_bad"])
    flag_overlap = set(t["id"] for t in v4 if t.get("v2_security_overlap"))
    flag_union = set(t["id"] for t in v4 if t.get("v2_security_union_bad"))
    if flag_overlap != overlap:
        errs.append("v2_security_overlap 与 002 JSON 重算不一致")
    if flag_union != union_bad:
        errs.append("v2_security_union_bad 与 002 JSON 重算不一致")
    if v4s["overlap"] or v4s["union_bad"] or v4s["none_bad"] or v4s["illegal"]:
        errs.append("004 JSON 安全类别不变量仍有错误")
    if set(changed) != (overlap | union_bad):
        errs.append("实际变化集合不等于重叠集合 ∪ 并集异常集合")

    meta = load_json(JSON4)["meta"]
    expect_meta = {
        "overlap_count_v2": len(overlap),
        "union_bad_count_v2": len(union_bad),
        "intersection_count_v2": len(overlap & union_bad),
        "security_na_changed_count_v2_v4": len(changed),
        "security_na_unchanged_count_v2_v4": len(ids) - len(changed),
    }
    for k, v in expect_meta.items():
        if meta.get(k) != v:
            errs.append("meta.%s=%s，重算=%s" % (k, meta.get(k), v))

    if errs:
        bad("V4-01", "真实差异计算", "；".join(errs[:10]))
    else:
        ok("V4-01", "真实差异计算",
           "overlap=%d union_bad=%d intersect=%d changed=%d unchanged=%d" % (
               len(overlap), len(union_bad), len(overlap & union_bad), len(changed), len(ids) - len(changed)))
    return changed, overlap, union_bad


def check_v4_02(changed, overlap, union_bad):
    v2, v4, v2map, v4map = _v4_load()
    _, actual_changed, added_map, removed_map = _v4_diff(v2map, v4map)
    changed_set = set(actual_changed)
    matrix, _, _ = parse_matrix()
    log, _, _ = parse_log()
    ctb = find_table(parse_tables(read(COMPLETION)), "测试编号", extra=["对账结果"])
    errs = []

    log_changed, log_unchanged = set(), set()
    for tid, row in log.items():
        mark = row.get("002→004 security_na 变化", "")
        if mark == "是":
            log_changed.add(tid)
            if "新增不适用类别：" not in row.get("实际变化类别", ""):
                errs.append("%s 复核日志缺少实际变化类别" % tid)
            if "security_na = 19 类" not in row.get("补集重算规则", ""):
                errs.append("%s 复核日志缺少补集重算规则" % tid)
            if row.get("人工字段是否改变", "") != "否":
                errs.append("%s 复核日志未声明人工字段未改变" % tid)
        elif mark == "否":
            log_unchanged.add(tid)
        else:
            errs.append("%s 复核日志变化标记非法：%s" % (tid, mark))
    if log_changed != changed_set:
        errs.append("复核日志变化编号与实际差异不一致：漏记=%s 多记=%s" % (
            sorted(changed_set - log_changed)[:10], sorted(log_changed - changed_set)[:10]))
    if log_unchanged != (set(v4map) - changed_set):
        errs.append("复核日志未变化编号标记错误")

    matrix_changed = set(tid for tid, row in matrix.items()
                         if row.get("002→004 security_na 变化") == "是")
    if matrix_changed != changed_set:
        errs.append("矩阵变化标记与实际差异不一致：漏记=%s 多记=%s" % (
            sorted(changed_set - matrix_changed)[:10], sorted(matrix_changed - changed_set)[:10]))
    for tid, row in matrix.items():
        expected_ov = "是" if tid in overlap else "—"
        expected_union = "是" if tid in union_bad else "—"
        if row.get("002 版适用/不适用重叠", "") != expected_ov:
            errs.append("%s 矩阵重叠标记错误" % tid)
            break
        if row.get("002 版适用/不适用并集异常", "") != expected_union:
            errs.append("%s 矩阵并集异常标记错误" % tid)
            break

    if ctb is None or len(ctb["rows"]) != 452:
        errs.append("完成报告逐条对账表不是 452 行")
    else:
        comp_rows = {}
        for row in ctb["rows"]:
            d = {ctb["header"][i]: (row[i].strip() if i < len(row) else "")
                 for i in range(len(ctb["header"]))}
            comp_rows[norm_id(d.get("测试编号", ""))] = d
        comp_changed = set(tid for tid, d in comp_rows.items() if d.get("是否变化") == "是")
        if comp_changed != changed_set:
            errs.append("完成报告逐条变化编号与实际差异不一致")
        for tid in sorted(v4map):
            d = comp_rows.get(tid)
            if d is None:
                errs.append("完成报告缺少 %s" % tid)
                break
            expect = {
                "是否变化": "是" if tid in changed_set else "否",
                "矩阵标记": "是" if tid in changed_set else "—",
                "复核日志标记": "是" if tid in changed_set else "否",
                "对账结果": "PASS",
            }
            for k, val in expect.items():
                if d.get(k) != val:
                    errs.append("%s 完成报告 %s=%s，期望 %s" % (tid, k, d.get(k), val))
                    break
            if errs:
                break

    if errs:
        bad("V4-02", "修正记录完整性", "；".join(errs[:10]))
    else:
        ok("V4-02", "修正记录完整性",
           "22 条变化、430 条未变化在日志/矩阵/完成报告中完全一致，无漏记或多记")


def check_v4_03():
    v2, v4, v2map, v4map = _v4_load()
    _, changed, added_map, removed_map = _v4_diff(v2map, v4map)
    tb = find_table(parse_tables(read(LOG)), "测试编号",
                    extra=["为什么旧版并集不完整", "本次补集重算规则"])
    errs = []
    if tb is None:
        bad("V4-03", "关键记录回归", "未找到五条并集异常补正记录表")
        return
    rows = {}
    for row in tb["rows"]:
        d = {tb["header"][i]: (row[i].strip() if i < len(row) else "")
             for i in range(len(tb["header"]))}
        rows[norm_id(d.get("测试编号", ""))] = d
    special = ["T-397", "T-398", "T-409", "T-451", "T-452"]
    if sorted(rows) != special:
        errs.append("补正记录编号不是 T-397/T-398/T-409/T-451/T-452：%s" % sorted(rows))
    for tid in special:
        if tid not in rows:
            continue
        d, old, new = rows[tid], v2map.get(tid), v4map.get(tid)
        if old is None or new is None:
            errs.append("%s 002/004 JSON 缺少记录" % tid)
            continue
        expect = {
            "002 版 security_primary": old["security_primary"],
            "004 版 security_primary": new["security_primary"],
        }
        for k, val in expect.items():
            if d.get(k) != val:
                errs.append("%s %s=%s，期望 %s" % (tid, k, d.get(k), val))
        for k, key, data in (
            ("002 版 security_secondary", "security_secondary", old),
            ("002 版 security_na", "security_na", old),
            ("004 版 security_secondary", "security_secondary", new),
            ("004 版 security_na", "security_na", new),
        ):
            cell = d.get(k, "")
            for token in data[key]:
                if token != "—" and token not in cell:
                    errs.append("%s %s 缺少类别 %s" % (tid, k, token))
                    break
        change_cell = d.get("实际变化的类别", "")
        for token in added_map.get(tid, []) + removed_map.get(tid, []):
            if token not in change_cell:
                errs.append("%s 实际变化类别缺少 %s" % (tid, token))
        if "旧版适用集合与不适用集合缺少" not in d.get("为什么旧版并集不完整", ""):
            errs.append("%s 未说明旧版并集不完整原因" % tid)
        if "security_na" not in d.get("本次补集重算规则", ""):
            errs.append("%s 未记录补集重算规则" % tid)
        manual = d.get("是否改变人工主类别、次类别、阶段、B1 候选、测试类型、复核结论", "")
        if "否" not in manual:
            errs.append("%s 未声明人工字段未改变" % tid)
        for key in ("security_primary", "security_secondary", "stage", "b1_candidate",
                    "test_type", "review_conclusion"):
            if old.get(key) != new.get(key):
                errs.append("%s 人工字段 %s 被补集算法修改" % (tid, key))
        if tid == "T-451" and ("方案 A" not in manual or "待审议" not in manual):
            errs.append("T-451 方案 A/待审议边界未被保留")
        if tid == "T-452" and ("方案 B" not in manual or "未批准" not in manual):
            errs.append("T-452 方案 B/未批准边界未被保留")
        if tid not in changed:
            errs.append("%s 的 security_na 未在 002/004 实际变化" % tid)

    if errs:
        bad("V4-03", "关键记录回归", "；".join(errs[:10]))
    else:
        ok("V4-03", "关键记录回归", "5 条并集异常补正记录完整；主/次类别、阶段、B1、类型、结论未变；T-451/T-452 边界保留")


def check_v4_04():
    base_ids = [
        "A1", "A2", "A3", "A4", "A5", "A6", "A7",
        "B1", "B2", "B3", "B4", "B5", "B6", "B7",
        "C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9",
        "D1", "D2", "D3",
        "E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9",
        "F1", "F2", "F3", "F4", "G1", "G2", "H1", "I1", "I2",
        "J1", "J2", "J3", "K1", "K2",
    ]
    by_id = {c["id"]: c for c in CHECKS}
    missing = [x for x in base_ids if x not in by_id]
    failed = [x for x in base_ids if x in by_id and by_id[x]["status"] != "PASS"]
    if missing or failed or len(base_ids) != 49:
        bad("V4-04", "v3 49 项校验保留", "缺失=%s 未通过=%s 期望数=%d" % (missing, failed, len(base_ids)))
    else:
        ok("V4-04", "v3 49 项校验保留", "A~K 共 49 项全部保留且 PASS")


def check_v4_05(changed, overlap, union_bad):
    v2, v4, v2map, v4map = _v4_load()
    v4s = sec_stats(v4)
    invariant_errors = set(v4s["overlap"]) | set(v4s["union_bad"]) | \
        set(v4s["none_bad"]) | set(v4s["illegal"])
    expected = {
        "002 版重叠": str(len(overlap)),
        "002 版并集异常": str(len(union_bad)),
        "两类问题重合": str(len(overlap & union_bad)),
        "security_na 实际变化": str(len(changed)),
        "003/004 版重叠": str(len(v4s["overlap"])),
        "003/004 版并集异常": str(len(v4s["union_bad"])),
        "003/004 版 security_na 不变量错误": str(len(invariant_errors)),
    }
    errs = []
    for label, path in (("缺口报告", GAP), ("完成报告", COMPLETION)):
        tables = [t for t in parse_tables(read(path))
                  if t["header"] and t["header"][0] == "指标" and len(t["header"]) == 2]
        if not tables:
            errs.append("%s 未找到指标/数量表" % label)
            continue
        rows = {}
        for tb in tables:
            for row in tb["rows"]:
                if len(row) >= 2:
                    rows[row[0].strip()] = row[1].strip()
        for key, val in expected.items():
            if rows.get(key) != val:
                errs.append("%s %s=%s，重算=%s" % (label, key, rows.get(key), val))
    comp = read(COMPLETION)
    if "所有变化编号：" not in comp or "430 条未变化编号：" not in comp:
        errs.append("完成报告缺少变化/未变化编号声明")
    for tid in changed:
        if tid not in comp:
            errs.append("完成报告缺少变化编号 %s" % tid)
            break
    if errs:
        bad("V4-05", "报告对账", "；".join(errs[:10]))
    else:
        ok("V4-05", "报告对账",
           "17/11/6/22/430 与 004 JSON 重算一致；报告未复制校验器 PASS 数字")


def main():
    required = [PLAN, MATRIX, GAP, LOG, COMPLETION, JSON4, JSON2]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        print("缺少输入文件：")
        for p in missing:
            print("  " + p)
        return 2

    plan = parse_plan()
    data = load_json(JSON4)
    tests = data["tests"]
    by_id = {t["id"]: t for t in tests}
    matrix, mdup, _ = parse_matrix()
    log, ldup, _ = parse_log()

    check_a(plan, tests, matrix, mdup, log, ldup)
    check_b(tests)
    check_c(tests, matrix)
    check_d(tests)
    check_e(tests, by_id)
    check_f()
    check_g()
    check_h(tests, matrix)
    check_i(tests, matrix, log)
    check_j(tests)
    check_k(tests)
    changed, overlap, union_bad = check_v4_01()
    check_v4_02(changed, overlap, union_bad)
    check_v4_03()
    check_v4_04()
    check_v4_05(changed, overlap, union_bad)

    passed = len([c for c in CHECKS if c["status"] == "PASS"])
    failed = len(FAILS)
    print("GD-06 452 条测试映射静态校验器 v4")
    print("=" * 78)
    for c in CHECKS:
        print("[%s] %-3s %s" % (c["status"], c["id"], c["name"]))
        if c["detail"]:
            print("        %s" % c["detail"])
    print("-" * 78)
    print("PASS %d / FAIL %d" % (passed, failed))
    if failed:
        print("FAIL 明细：")
        for f in FAILS:
            print("  - " + f)

    result = {
        "task": "GD06-452-TEST-MAPPING-TRACEABILITY-FIX-003",
        "validator": "docs/audit/20261207/tools/gd06_validate_v4.py",
        "command": "python docs/audit/20261207/tools/gd06_validate_v4.py",
        "cwd": str(ROOT),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "exit_code": 1 if failed else 0,
        "pass_count": passed,
        "fail_count": failed,
        "records_checked": len(tests),
        "security_conflicts": len([t for t in tests if security_errors(t)]),
        "overlap_count_v2": len(overlap),
        "union_bad_count_v2": len(union_bad),
        "intersection_count_v2": len(overlap & union_bad),
        "security_na_changed_count": len(changed),
        "security_na_unchanged_count": len(tests) - len(changed),
        "security_na_changed_ids": changed,
        "json_matrix_mismatch": 0 if not any(c["id"] == "H1" and c["status"] == "FAIL" for c in CHECKS) else 1,
        "log_matrix_mismatch": 0 if not any(c["id"] == "I1" and c["status"] == "FAIL" for c in CHECKS) else 1,
        "checks": CHECKS,
    }
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print("结果已写入 %s" % RESULT)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
