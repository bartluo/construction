#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GD06 452 条测试映射静态校验器 v2（GD06-452-TEST-MAPPING-REVIEW-FIX-001）

与 001 版校验器的差异：001 只检查“报告里手写数字之和是否等于 452”。
v2 真实读取原始测试计划与 002 矩阵，从矩阵逐行重算全部统计，再与缺口报告逐项对账。

校验范围：
  A. 原始测试完整性（编号唯一/无缺号/名称与断言逐项一致/合成名称标记）
  B. 映射完整性（复核记录/阶段/类型/置信度/NOT TESTED/三分类合法）
  C. 报告对账（从矩阵重算阶段、B1、19 类安全基线、9 表三分类、PG/静态/API 数量）
  D. 设计依据（路径存在、章节 token 存在、T-449~T-452 不得错指）
  E. 规则回归（针对 001 版六类已发现问题的回归断言）

本脚本只读文档，不连接数据库，不执行测试。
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
MATRIX = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_002.md"
GAP = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_002.md"
LOG = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_LOG_001.md"
COMPLETION = OUT_DIR / "GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_001.md"
JSON2 = TOOLS_DIR / "gd06_tests_mapped_002.json"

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

STAGES = {"B1", "B2", "P2", "P3", "P1", "REVIEW"}
CONF = {"HIGH", "MEDIUM", "LOW"}
B1V = {"YES", "NO", "REVIEW"}
CONCLUSIONS = {"ACCEPT", "CORRECT", "REVIEW"}

FAILS = []
PASSES = []


def ok(name, detail=""):
    PASSES.append("%s%s" % (name, ("：" + detail) if detail else ""))


def bad(name, detail):
    FAILS.append("%s：%s" % (name, detail))


# --------------------------------------------------------------------------
# 解析工具
# --------------------------------------------------------------------------
def parse_tables(text):
    """解析所有 Markdown 表格，返回 [{header, rows}]。"""
    tables = []
    cur = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 2:
            cells = [c.strip() for c in s[1:-1].split("|")]
            if cur is None:
                cur = {"header": cells, "rows": []}
                tables.append(cur)
            elif all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells):
                continue
            else:
                cur["rows"].append(cells)
        else:
            cur = None
    return tables


def find_table(tables, first, extra=None, ncols=None):
    for t in tables:
        if not t["header"] or t["header"][0] != first:
            continue
        if extra and not all(e in t["header"] for e in extra):
            continue
        if ncols is not None and len(t["header"]) != ncols:
            continue
        return t
    return None


def norm_id(raw):
    m = re.search(r"T-(\d+)", raw or "")
    if not m:
        return None
    return "T-%03d" % int(m.group(1))


def norm_name(s):
    return re.sub(r"\s+", " ", (s or "").replace("**", "")).strip()


def col_index(header, names):
    for i, h in enumerate(header):
        for n in names:
            if n in h:
                return i
    return None


def parse_plan():
    """独立解析原始测试计划，返回 {id: {"name","assertion","layer","real_pg"}}。"""
    text = PLAN.read_text(encoding="utf-8")
    tables = parse_tables(text)
    out = {}
    for t in tables:
        h = t["header"]
        id_i = col_index(h, ["编号"])
        if id_i is None:
            continue
        name_i = col_index(h, ["测试", "场景"])
        asrt_i = col_index(h, ["关键断言", "预期结果", "预期"])
        layer_i = col_index(h, ["层级"])
        for row in t["rows"]:
            if id_i >= len(row):
                continue
            tid = norm_id(row[id_i])
            if not tid:
                continue
            if tid in out:
                continue
            out[tid] = {
                "name": norm_name(row[name_i]) if name_i is not None and name_i < len(row) else "",
                "assertion": norm_name(row[asrt_i]) if asrt_i is not None and asrt_i < len(row) else "",
                "layer": norm_name(row[layer_i]) if layer_i is not None and layer_i < len(row) else "",
            }
    return out


def split_tables(cell):
    cell = (cell or "").strip()
    if cell in ("", "0", "—", "-"):
        return []
    return [x for x in re.split(r"[、,]", cell) if x and x not in ("0", "—")]


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------
def main():
    if not MATRIX.exists() or not GAP.exists() or not LOG.exists() or not COMPLETION.exists():
        print("缺少 002 版产物，请先运行 gd06_mapping_tool_v2.py")
        return 2

    plan = parse_plan()
    mtext = MATRIX.read_text(encoding="utf-8")
    gtext = GAP.read_text(encoding="utf-8")
    ltext = LOG.read_text(encoding="utf-8")
    ctext = COMPLETION.read_text(encoding="utf-8")

    mtables = parse_tables(mtext)
    gtables = parse_tables(gtext)
    ltables = parse_tables(ltext)

    detail = find_table(mtables, "测试编号")
    if not detail:
        print("未找到矩阵明细表")
        return 2
    H = detail["header"]
    idx = {name: i for i, name in enumerate(H)}

    def cell(row, name):
        i = idx.get(name)
        return row[i].strip() if i is not None and i < len(row) else ""

    rows = [r for r in detail["rows"] if re.match(r"^T-\d{3}$", cell(r, "测试编号"))]

    # ---------------- A. 原始测试完整性 ----------------
    ids = [cell(r, "测试编号") for r in rows]
    if len(rows) == 452:
        ok("A1 矩阵条目数", "452")
    else:
        bad("A1 矩阵条目数", "期望 452，实际 %d" % len(rows))

    if len(set(ids)) == 452:
        ok("A2 编号唯一", "452 个唯一编号")
    else:
        bad("A2 编号唯一", "重复编号 %s" % [k for k, v in Counter(ids).items() if v > 1])

    expect = ["T-%03d" % i for i in range(1, 453)]
    missing = [x for x in expect if x not in set(ids)]
    if not missing:
        ok("A3 无缺号", "T-001~T-452 连续")
    else:
        bad("A3 无缺号", "缺失 %s" % missing)

    name_bad, asrt_bad, synth_bad = [], [], []
    for r in rows:
        tid = cell(r, "测试编号")
        p = plan.get(tid)
        if not p:
            name_bad.append(tid + "(计划中未找到)")
            continue
        if p["name"]:
            if norm_name(cell(r, "测试名称")) != p["name"]:
                name_bad.append(tid)
            if cell(r, "名称来源") != "原始":
                synth_bad.append(tid + "(有原始名称却标合成)")
        else:
            if cell(r, "名称来源") != "合成":
                synth_bad.append(tid + "(无原始名称却标原始)")
        if p["assertion"] and norm_name(cell(r, "原始断言")) != p["assertion"]:
            asrt_bad.append(tid)
    if not name_bad:
        ok("A4 名称与原始计划一致", "452 条")
    else:
        bad("A4 名称与原始计划一致", "%d 条不一致 %s" % (len(name_bad), name_bad[:10]))
    if not asrt_bad:
        ok("A5 关键断言与原始计划一致", "452 条")
    else:
        bad("A5 关键断言与原始计划一致", "%d 条不一致 %s" % (len(asrt_bad), asrt_bad[:10]))
    if not synth_bad:
        ok("A6 合成名称明确标记", "与原始计划一一对应")
    else:
        bad("A6 合成名称明确标记", "%s" % synth_bad[:10])

    # ---------------- B. 映射完整性 ----------------
    logtable = find_table(ltables, "测试编号", extra=["复核结论"])
    if not logtable:
        bad("B1 复核记录", "未找到复核日志明细表")
    else:
        log_ids = [r[0] for r in logtable["rows"] if re.match(r"^T-\d{3}$", r[0])]
        if sorted(log_ids) == expect:
            ok("B1 复核记录完整", "452 条且无重复")
        else:
            bad("B1 复核记录完整", "缺失/重复：%s" % (
                sorted(set(expect) - set(log_ids)) + [k for k, v in Counter(log_ids).items() if v > 1]))

    e_stage, e_type, e_conf, e_exec, e_sec, e_cov = [], [], [], [], [], []
    for r in rows:
        tid = cell(r, "测试编号")
        if cell(r, "阶段") not in STAGES:
            e_stage.append(tid)
        if not cell(r, "测试类型"):
            e_type.append(tid)
        if cell(r, "置信度") not in CONF:
            e_conf.append(tid)
        if cell(r, "执行状态") != "NOT TESTED":
            e_exec.append(tid)
        prim = cell(r, "主安全类别")
        secs = [x for x in re.split(r"[、,]", cell(r, "次安全类别")) if x and x != "—"]
        if prim not in SEC_CATEGORIES and prim != "NONE":
            e_sec.append("%s(主=%s)" % (tid, prim))
        for s in secs:
            if s not in SEC_CATEGORIES:
                e_sec.append("%s(次=%s)" % (tid, s))
        d = split_tables(cell(r, "DIRECT 覆盖表"))
        sh = split_tables(cell(r, "SHARED 覆盖表"))
        rf = split_tables(cell(r, "REFERENCE 表"))
        allt = d + sh + rf
        if any(x not in FIRST_BATCH for x in allt):
            e_cov.append("%s(非第一批表)" % tid)
        if len(set(d) & set(sh)) or len(set(d) & set(rf)) or len(set(sh) & set(rf)):
            e_cov.append("%s(同一表跨分类重复)" % tid)
        if allt and (not cell(r, "归类依据") or cell(r, "设计依据") in ("", "—")):
            e_cov.append("%s(覆盖无依据)" % tid)

    for name, lst in [("B2 阶段归属", e_stage), ("B3 测试类型", e_type), ("B4 置信度", e_conf),
                      ("B5 NOT TESTED", e_exec), ("B6 安全类别合法", e_sec),
                      ("B7 三分类合法", e_cov)]:
        if not lst:
            ok(name, "452 条全部通过")
        else:
            bad(name, "%d 条异常 %s" % (len(lst), lst[:10]))

    # ---------------- C. 报告对账 ----------------
    stage_c = Counter(cell(r, "阶段") for r in rows)
    b1_c = Counter(cell(r, "B1 候选") for r in rows)
    type_c = Counter(cell(r, "测试类型") for r in rows)
    prim_c = Counter(cell(r, "主安全类别") for r in rows)
    sec_c = Counter()
    cover_c = Counter()
    for r in rows:
        prim = cell(r, "主安全类别")
        secs = [x for x in re.split(r"[、,]", cell(r, "次安全类别")) if x and x != "—"]
        for s in secs:
            sec_c[s] += 1
        for c in set([prim] + secs):
            if c in SEC_CATEGORIES:
                cover_c[c] += 1

    tstat = {}
    for tbl in FIRST_BATCH:
        d = [r for r in rows if tbl in split_tables(cell(r, "DIRECT 覆盖表"))]
        sh = [r for r in rows if tbl in split_tables(cell(r, "SHARED 覆盖表"))]
        rf = [r for r in rows if tbl in split_tables(cell(r, "REFERENCE 表"))]

        def txt(r):
            return cell(r, "测试名称") + " " + cell(r, "原始断言")

        def cats(r):
            return set([cell(r, "主安全类别")] + [x for x in re.split(r"[、,]", cell(r, "次安全类别")) if x and x != "—"])

        tstat[tbl] = {
            "direct": len(d), "shared": len(sh), "reference": len(rf),
            "pg": len([r for r in d if cell(r, "测试类型") != "静态检查"]),
            "static": len([r for r in d if cell(r, "测试类型") == "静态检查"]),
            "neg": len([r for r in d if cell(r, "测试类型") == "权限负向测试"]),
            "rls": len([r for r in d if "RLS" in cats(r)]),
            "noctx": len([r for r in d if re.search(r"无上下文|空 scope|缺 tenant_id|缺 project_scope", txt(r))]),
            "xtenant": len([r for r in d if "跨租户" in txt(r)]),
            "xproject": len([r for r in d if "跨项目" in txt(r)]),
            "cfk": len([r for r in d if "复合外键" in cats(r)]),
            "uq": len([r for r in d if "唯一键/NULLS NOT DISTINCT" in cats(r)]),
            "perm": len([r for r in d if "RBAC/权限边界" in cats(r)]),
        }

    def cmp_map(label, computed, table, key_names, val_names, allow_extra=False):
        if not table:
            bad(label, "报告中未找到对账表")
            return
        idxs = []
        for kn, vn in zip(key_names, val_names):
            ki = table["header"].index(kn) if kn in table["header"] else None
            vi = table["header"].index(vn) if vn in table["header"] else None
            idxs.append((ki, vi))
        before, compared = len(FAILS), 0
        for row in table["rows"]:
            for ki, vi in idxs:
                if ki is None or vi is None or ki >= len(row) or vi >= len(row):
                    continue
                k, v = row[ki].strip(), row[vi].strip()
                if k not in computed:
                    if allow_extra:
                        continue
                    bad(label, "报告出现未知键 %s" % k)
                    continue
                if str(computed[k]) != v:
                    bad(label, "%s 矩阵=%s 报告=%s" % (k, computed[k], v))
                else:
                    compared += 1
        if len(FAILS) == before:
            ok(label, "%d 项与矩阵重算一致" % compared)

    # 矩阵 2.1/2.2/2.3
    cmp_map("C1 矩阵阶段分布", dict(stage_c), find_table(mtables, "阶段", ncols=2), ["阶段"], ["数量"])
    cmp_map("C2 矩阵 B1 分布", dict(b1_c), find_table(mtables, "B1 候选", ncols=2), ["B1 候选"], ["数量"])
    cmp_map("C3 矩阵类型分布", dict(type_c), find_table(mtables, "测试类型", ncols=2), ["测试类型"], ["数量"])

    # 矩阵 2.4 与缺口报告 5 的 DIRECT/SHARED/REFERENCE
    m24 = find_table(mtables, "表", extra=["DIRECT", "SHARED", "REFERENCE"], ncols=4)
    if m24:
        before = len(FAILS)
        for row in m24["rows"]:
            tbl = row[0].strip()
            if tbl not in tstat:
                bad("C4 矩阵 9 表覆盖", "未知表 %s" % tbl)
                continue
            for i, k in [(1, "direct"), (2, "shared"), (3, "reference")]:
                if str(tstat[tbl][k]) != row[i].strip():
                    bad("C4 矩阵 9 表覆盖", "%s %s 矩阵=%s 报告=%s" % (tbl, k, tstat[tbl][k], row[i].strip()))
        if len(FAILS) == before:
            ok("C4 矩阵 9 表覆盖", "%d 行 DIRECT/SHARED/REFERENCE 与逐条重算一致" % len(m24["rows"]))
    else:
        bad("C4 矩阵 9 表覆盖", "未找到 2.4 表")

    # 缺口报告 1/2/3
    cmp_map("C5 缺口报告阶段分布", dict(stage_c), find_table(gtables, "阶段", ncols=2), ["阶段"], ["数量"])
    cmp_map("C6 缺口报告 B1 分布", dict(b1_c), find_table(gtables, "B1 候选", ncols=2), ["B1 候选"], ["数量"])
    cmp_map("C7 缺口报告类型分布", dict(type_c), find_table(gtables, "测试类型", ncols=2), ["测试类型"], ["数量"])

    # 缺口报告 4：19 类
    g4 = find_table(gtables, "序号", extra=["安全类别"])
    if g4:
        before = len(FAILS)
        for row in g4["rows"]:
            cat = row[1].strip()
            if cat.startswith("（不适用"):
                if str(prim_c["NONE"]) != row[2].strip():
                    bad("C8 19 类安全基线", "NONE 主类别 矩阵=%s 报告=%s" % (prim_c["NONE"], row[2].strip()))
                continue
            if cat not in SEC_CATEGORIES:
                bad("C8 19 类安全基线", "未知类别 %s" % cat)
                continue
            for i, computed in [(2, prim_c[cat]), (3, sec_c[cat]), (4, cover_c[cat])]:
                if str(computed) != row[i].strip():
                    bad("C8 19 类安全基线", "%s 列%d 矩阵=%s 报告=%s" % (cat, i, computed, row[i].strip()))
        if len(FAILS) == before:
            ok("C8 19 类安全基线", "%d 行主/次/覆盖计数与矩阵重算一致" % len(g4["rows"]))
        total = sum(int(r[2].strip()) for r in g4["rows"] if r[2].strip().isdigit())
        if total != 452:
            bad("C9 主类别合计", "合计 %d ≠ 452" % total)
        else:
            ok("C9 主类别合计", "452")
    else:
        bad("C8 19 类安全基线", "未找到 19 类统计表")

    # 缺口报告 5：9 表 14 项
    g5 = find_table(gtables, "表", extra=["DIRECT", "未覆盖设计不变量"])
    if g5:
        hdr = g5["header"]
        before = len(FAILS)
        for row in g5["rows"]:
            tbl = row[0].strip()
            if tbl not in tstat:
                bad("C10 9 表逐表统计", "未知表 %s" % tbl)
                continue
            for col in ["DIRECT", "SHARED", "REFERENCE", "真实PG", "静态", "权限负向",
                        "专项RLS", "无上下文", "跨租户负向", "跨项目负向", "复合FK", "唯一键", "权限边界"]:
                if col not in hdr:
                    bad("C10 9 表逐表统计", "缺列 %s" % col)
                    continue
                v = row[hdr.index(col)].strip()
                key = {"DIRECT": "direct", "SHARED": "shared", "REFERENCE": "reference",
                       "真实PG": "pg", "静态": "static", "权限负向": "neg", "专项RLS": "rls",
                       "无上下文": "noctx", "跨租户负向": "xtenant", "跨项目负向": "xproject",
                       "复合FK": "cfk", "唯一键": "uq", "权限边界": "perm"}[col]
                if str(tstat[tbl][key]) != v:
                    bad("C10 9 表逐表统计", "%s %s 矩阵=%s 报告=%s" % (tbl, col, tstat[tbl][key], v))
        if len(FAILS) == before:
            ok("C10 9 表逐表统计", "%d 表 × 13 项与逐条重算一致" % len(g5["rows"]))
    else:
        bad("C10 9 表逐表统计", "未找到 9 表统计表")

    # 与 JSON 一致性
    if JSON2.exists():
        j = json.loads(JSON2.read_text(encoding="utf-8"))["tests"]
        if Counter(t["stage"] for t in j) == stage_c:
            ok("C11 矩阵与 JSON 阶段一致", "452 条")
        else:
            bad("C11 矩阵与 JSON 阶段一致", "矩阵 %s / JSON %s" % (dict(stage_c), dict(Counter(t["stage"] for t in j))))
    else:
        bad("C11 矩阵与 JSON 一致", "缺少 JSON")

    # ---------------- D. 设计依据 ----------------
    docs = {}
    for d in [ROOT / "docs/engineering", ROOT / "docs/audit/20261207", ROOT / "docs"]:
        if d.exists():
            for f in d.glob("*.md"):
                docs.setdefault(f.name, f)
    d_bad, d_missing, d_tok = [], [], []
    per_id_basis = {}
    for r in rows:
        tid = cell(r, "测试编号")
        basis = cell(r, "设计依据")
        per_id_basis[tid] = basis
        for item in [x for x in basis.split("；") if x.strip()]:
            m = re.match(r"^\s*([^\s§]+)\s*§(.+)$", item.strip())
            if not m:
                d_bad.append("%s 格式异常(%s)" % (tid, item[:30]))
                continue
            fname, token = m.group(1), m.group(2).strip()
            f = docs.get(fname)
            if not f:
                d_missing.append("%s 文件不存在(%s)" % (tid, fname))
                continue
            if token not in f.read_text(encoding="utf-8"):
                d_tok.append("%s %s §%s 不存在" % (tid, fname, token))
    if not d_bad and not d_missing:
        ok("D1 设计依据路径", "全部文件存在且格式合法")
    else:
        bad("D1 设计依据路径", "%s" % (d_bad + d_missing)[:10])
    if not d_tok:
        ok("D2 设计依据章节存在", "全部 token 在对应文件中命中")
    else:
        bad("D2 设计依据章节存在", "%d 条 %s" % (len(d_tok), d_tok[:10]))

    # ---------------- E. 规则回归 ----------------
    reg = []

    def getrow(tid):
        for r in rows:
            if cell(r, "测试编号") == tid:
                return r
        return None

    for tid in ("T-003", "T-004"):
        r = getrow(tid)
        if r and (split_tables(cell(r, "DIRECT 覆盖表")) or split_tables(cell(r, "SHARED 覆盖表"))):
            reg.append("%s 仍被计入 9 表覆盖" % tid)
    r7 = getrow("T-007")
    if r7 and "API" not in cell(r7, "测试类型"):
        reg.append("T-007 未被识别为 API/集成测试（当前 %s）" % cell(r7, "测试类型"))
    for tid in ("T-025", "T-026", "T-027"):
        r = getrow(tid)
        if r and "period_closes" in (cell(r, "设计依据") + cell(r, "DIRECT 覆盖表")
                                     + cell(r, "SHARED 覆盖表") + cell(r, "REFERENCE 表")):
            reg.append("%s 仍错误归属 period_closes" % tid)
    for tid in ("T-416", "T-417", "T-418"):
        r = getrow(tid)
        if r and "P3" not in cell(r, "依赖约束"):
            reg.append("%s 未显示 P3 依赖" % tid)
    for tid in ("T-449", "T-450"):
        if "TTL-01" not in per_id_basis.get(tid, ""):
            reg.append("%s 未指向 TTL-01" % tid)
    for tid in ("T-451", "T-452"):
        if "AUDIT-01" not in per_id_basis.get(tid, ""):
            reg.append("%s 未指向 AUDIT-01" % tid)
    if "R16-B02" in per_id_basis.get("T-451", ""):
        reg.append("T-451 仍错误指向 R16-B02")
    r452 = getrow("T-452")
    if r452 and cell(r452, "B1 候选") == "YES":
        reg.append("T-452 仍进入 B1 YES 候选")
    if not reg:
        ok("E1 规则回归", "7 条回归断言全部通过")
    else:
        bad("E1 规则回归", "；".join(reg))

    # ---------------- F. Markdown 结构 ----------------
    req = {
        "矩阵": (mtext, ["# GD06 452 条测试映射矩阵 002", "## 1. 452 条映射明细", "## 2. 统计摘要",
                       "Supersedes 001 for current mapping review; 001 retained as historical snapshot."]),
        "缺口报告": (gtext, ["# GD06 452 条测试覆盖缺口报告 002", "## 1. 阶段分布", "## 5. 第一批 9 张表逐表覆盖统计",
                        "Supersedes 001 for current mapping review; 001 retained as historical snapshot."]),
        "复核日志": (ltext, ["# GD06 452 条测试映射人工复核记录 001", "## 2. 逐条复核记录"]),
        "完成报告": (ctext, ["# GD06 452 条测试映射独立复核完成报告 001", "## 6. 执行与状态声明"]),
    }
    s_bad = []
    for label, (text, needles) in req.items():
        for n in needles:
            if n not in text:
                s_bad.append("%s 缺 %s" % (label, n))
    if not s_bad:
        ok("F1 Markdown 结构", "四份产物必需章节齐全")
    else:
        bad("F1 Markdown 结构", "；".join(s_bad))

    # 表格列数一致性
    w_bad = []
    for label, tabs in [("矩阵", mtables), ("缺口报告", gtables), ("复核日志", ltables)]:
        for t in tabs:
            for r in t["rows"]:
                if len(r) != len(t["header"]):
                    w_bad.append("%s %s 行 %d 列≠%d" % (label, t["header"][0], len(r), len(t["header"])))
                    break
    if not w_bad:
        ok("F2 表格列数一致", "全部表格行/列匹配")
    else:
        bad("F2 表格列数一致", "；".join(w_bad[:6]))

    # 执行状态与禁止事项
    if re.search(r"测试执行 / 通过 / 失败 / 跳过 \| 0 / 0 / 0 / 0", gtext + ctext):
        ok("G1 未执行测试", "执行/通过/失败/跳过 均为 0")
    else:
        bad("G1 未执行测试", "未找到 0/0/0/0 声明")
    if "452" in gtext and "NOT TESTED" in gtext:
        ok("G2 NOT TESTED 452", "缺口报告已声明")
    else:
        bad("G2 NOT TESTED 452", "缺口报告未声明")

    # ---------------- 汇总 ----------------
    print("=" * 70)
    print("GD06 静态校验 v2 结果")
    print("=" * 70)
    for p in PASSES:
        print("[PASS] " + p)
    for f in FAILS:
        print("[FAIL] " + f)
    print("-" * 70)
    print("PASS %d / FAIL %d" % (len(PASSES), len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
