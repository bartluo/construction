#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GD06 B1 候选范围审议静态一致性校验器 v1.

只读取 Markdown/JSON 与 Git 状态，不连接数据库、不执行测试、不修改原始审计基线。
校验通过不代表真实 PostgreSQL 测试通过，也不代表 Design Gate PASS 或 B1 已授权。
"""
import json
import os
import platform
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
OUT_DIR = TOOLS_DIR.parent
AUDIT07 = OUT_DIR.parent / "20261207"
ROOT = OUT_DIR.parents[2]

JSON4 = AUDIT07 / "tools/gd06_tests_mapped_004.json"
YES_DOC = OUT_DIR / "GD06_B1_27_YES_TESTS_REVIEW_001.md"
REVIEW_DOC = OUT_DIR / "GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md"
GAP_DOC = OUT_DIR / "GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md"
SCOPE_DOC = OUT_DIR / "GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md"
DECISION_DOC = OUT_DIR / "GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md"
TOTAL_DOC = OUT_DIR / "GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md"
RESULT = TOOLS_DIR / "gd06_b1_scope_review_validator_v1_result.json"

HISTORY_PATHS = [
    "docs/audit/20261207/GD06_452_TEST_MAPPING_MATRIX_004.md",
    "docs/audit/20261207/GD06_452_TEST_COVERAGE_GAP_REPORT_004.md",
    "docs/audit/20261207/GD06_452_TEST_MAPPING_REVIEW_LOG_003.md",
    "docs/audit/20261207/GD06_452_TEST_MAPPING_REVIEW_COMPLETION_REPORT_003.md",
    "docs/audit/20261207/tools/gd06_tests_mapped_004.json",
    "docs/audit/20261207/tools/gd06_validate_v4.py",
    "docs/audit/20261207/tools/gd06_validate_v4_result.json",
    "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md",
]
EXPECTED_ENGINEERING_UNCHANGED = [
    "docs/engineering/P0_B_DESIGN_REVIEW_TEST_PLAN.md",
    "docs/engineering/04_DATABASE_DESIGN.md",
    "docs/engineering/05_DATA_DICTIONARY.md",
    "docs/engineering/P0_B_DESIGN_REVIEW_REVISION_REPORT.md",
]
FIRST_BATCH = [
    "companies", "users", "roles", "permissions", "role_permissions",
    "project_groups", "projects", "project_teams", "user_roles",
]
EXPECTED_YES = [f"T-{i:03d}" for i in (1, 3, 4, 5, 9, 10, 11, 12, 13, 14, 25, 26, 27, 251, 398, 399, 404, 405, 406, 407, 408, 410, 411, 412, 413, 449, 450)]
EXPECTED_REVIEW = ["T-006", "T-409", "T-414", "T-415", "T-416", "T-417", "T-418", "T-451"]
P3_IDS = ["T-409", "T-414", "T-415", "T-416", "T-417", "T-418"]
ALLOWED_STATUS = {"PROPOSED_MUST", "PROPOSED_CONDITIONAL", "PROPOSED_REMOVE", "PROPOSED_SPLIT", "PROPOSED_REVIEW"}
ALLOWED_CATEGORY = {"B1 必须执行（真实 PostgreSQL）", "B1 必须执行（静态检查）", "条件候选", "拆分测试", "负责人审议", "排除项"}
EXPECTED_FILES = [
    TOTAL_DOC, YES_DOC, REVIEW_DOC, GAP_DOC, SCOPE_DOC, DECISION_DOC,
    TOOLS_DIR / "gd06_b1_scope_review_validator_v1.py",
]

CHECKS = []
FAILURES = []


def ok(cid, name, detail=""):
    CHECKS.append({"id": cid, "name": name, "status": "PASS", "detail": detail})


def bad(cid, name, detail):
    CHECKS.append({"id": cid, "name": name, "status": "FAIL", "detail": detail})
    FAILURES.append({"id": cid, "name": name, "detail": detail})


def read(path):
    return Path(path).read_text(encoding="utf-8")


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def parse_table(path, first_header, required=()):
    lines = read(path).splitlines()
    header = None
    rows = []
    in_table = False
    for line in lines:
        if not line.strip().startswith("|"):
            if in_table:
                break
            continue
        cells = split_row(line)
        if header is None:
            if cells and cells[0] == first_header and all(r in cells for r in required):
                header = cells
                in_table = True
            continue
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
            continue
        if len(cells) < len(header):
            cells = cells + [""] * (len(header) - len(cells))
        rows.append({header[i]: cells[i].strip() for i in range(len(header))})
    if header is None:
        return None, []
    return header, rows


def ids(rows, key="测试编号"):
    return [r.get(key, "") for r in rows]


def dupes(seq):
    return sorted(k for k, v in Counter(seq).items() if v > 1)


def git(args):
    try:
        p = subprocess.run(["git"] + args, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as exc:
        return 99, "", str(exc)


def main():
    data = json.loads(read(JSON4))
    tests = data["tests"]
    by_id = {t["id"]: t for t in tests}
    all_ids = [t["id"] for t in tests]
    yes_from_json = [t["id"] for t in tests if t.get("b1_candidate") == "YES"]
    review_from_json = [t["id"] for t in tests if t.get("b1_candidate") == "REVIEW"]
    no_from_json = [t["id"] for t in tests if t.get("b1_candidate") == "NO"]

    # A. 004 基线与 JSON 完整性
    if len(tests) == 452 and set(all_ids) == {f"T-{i:03d}" for i in range(1, 453)} and not dupes(all_ids):
        ok("A1", "452 条编号完整连续且无重复", "JSON 中 T-001 至 T-452 完整且唯一；JSON 数组顺序不参与判定")
    else:
        bad("A1", "452 条编号完整连续且无重复", f"count={len(tests)} dupes={dupes(all_ids)}")
    if (len(yes_from_json), len(review_from_json), len(no_from_json)) == (27, 8, 417):
        ok("A2", "004 B1 分布重算", "YES=27，REVIEW=8，NO=417")
    else:
        bad("A2", "004 B1 分布重算", f"YES={len(yes_from_json)} REVIEW={len(review_from_json)} NO={len(no_from_json)}")
    yes_types = Counter(t["test_type"] for t in tests if t.get("b1_candidate") == "YES")
    if yes_types.get("真实 PostgreSQL 测试") == 23 and yes_types.get("静态检查") == 4:
        ok("A3", "YES 测试方式拆分", "真实 PostgreSQL=23，静态检查=4")
    else:
        bad("A3", "YES 测试方式拆分", dict(yes_types))
    if review_from_json == EXPECTED_REVIEW:
        ok("A4", "8 条 REVIEW 清单一致", ",".join(EXPECTED_REVIEW))
    else:
        bad("A4", "8 条 REVIEW 清单一致", ",".join(review_from_json))
    if all(t.get("exec_status") == "NOT TESTED" for t in tests):
        ok("A5", "452 条全部 NOT TESTED", "exec_status 全为 NOT TESTED")
    else:
        bad("A5", "452 条全部 NOT TESTED", "存在非 NOT TESTED 记录")

    # B. 27 条 YES 逐条审议
    _, yes_rows = parse_table(YES_DOC, "测试编号", ["审议状态", "证据位置", "审议理由"])
    yes_ids = ids(yes_rows)
    if yes_ids == EXPECTED_YES and not dupes(yes_ids):
        ok("B1", "27 条 YES 全部逐条审议且无重复", f"rows={len(yes_ids)}")
    else:
        bad("B1", "27 条 YES 全部逐条审议且无重复", f"rows={len(yes_ids)} dupes={dupes(yes_ids)} ids={yes_ids}")
    bad_status = [r["测试编号"] for r in yes_rows if r.get("审议状态") not in ALLOWED_STATUS]
    if not bad_status and all(r.get("004 原始标记") == "YES" for r in yes_rows):
        ok("B2", "YES 审议状态和原始标记合法", "状态互斥且原始标记均为 YES")
    else:
        bad("B2", "YES 审议状态和原始标记合法", f"bad_status={bad_status}")
    missing_evidence = [r["测试编号"] for r in yes_rows if not r.get("证据位置") or not r.get("审议理由")]
    if not missing_evidence:
        ok("B3", "每条 YES 均有证据位置和审议理由", "27/27 完整")
    else:
        bad("B3", "每条 YES 均有证据位置和审议理由", ",".join(missing_evidence))
    yes_map = {r["测试编号"]: r for r in yes_rows}
    if (yes_map.get("T-014", {}).get("审议状态") == "PROPOSED_SPLIT" and
            yes_map.get("T-399", {}).get("审议状态") == "PROPOSED_SPLIT" and
            yes_map.get("T-026", {}).get("审议状态") == "PROPOSED_CONDITIONAL"):
        ok("B4", "YES 关键边界结论保持", "T-014/T-399 拆分，T-026 条件")
    else:
        bad("B4", "YES 关键边界结论保持", "关键记录审议状态不符合预期")

    # C. 8 条 REVIEW 逐条处置
    _, rev_rows = parse_table(REVIEW_DOC, "测试编号", ["审议状态", "独立结论", "证据位置"])
    rev_ids = ids(rev_rows)
    if rev_ids == EXPECTED_REVIEW and not dupes(rev_ids):
        ok("C1", "8 条 REVIEW 全部逐条处置且无重复", f"rows={len(rev_ids)}")
    else:
        bad("C1", "8 条 REVIEW 全部逐条处置且无重复", f"rows={len(rev_ids)} ids={rev_ids}")
    bad_rev_status = [r["测试编号"] for r in rev_rows if r.get("审议状态") not in ALLOWED_STATUS]
    missing_rev = [r["测试编号"] for r in rev_rows if not r.get("独立结论") or not r.get("证据位置") or not r.get("前置条件")]
    if not bad_rev_status and not missing_rev and all(r.get("004 原始标记") == "REVIEW" for r in rev_rows):
        ok("C2", "REVIEW 状态、证据与前置条件完整", "8/8 完整且状态合法")
    else:
        bad("C2", "REVIEW 状态、证据与前置条件完整", f"bad_status={bad_rev_status} missing={missing_rev}")
    rev_text = read(REVIEW_DOC)
    req_tokens = ["T-006", "PROPOSED_REMOVE", "T-409", "PROPOSED_SPLIT", "T-414", "T-415",
                  "T-416", "T-417", "T-418", "T-451", "方案 A 待审议候选", "P3"]
    if all(tok in rev_text for tok in req_tokens):
        ok("C3", "REVIEW 关键处置边界存在", "P1/P3 排除与 T-451 待审议边界均已写入")
    else:
        bad("C3", "REVIEW 关键处置边界存在", [t for t in req_tokens if t not in rev_text])
    review_map = {r["测试编号"]: r for r in rev_rows}
    expected_rev_status = {
        "T-006": "PROPOSED_REMOVE", "T-409": "PROPOSED_SPLIT", "T-414": "PROPOSED_REMOVE",
        "T-415": "PROPOSED_REMOVE", "T-416": "PROPOSED_SPLIT", "T-417": "PROPOSED_SPLIT",
        "T-418": "PROPOSED_SPLIT", "T-451": "PROPOSED_REVIEW",
    }
    wrong = [tid for tid, st in expected_rev_status.items() if review_map.get(tid, {}).get("审议状态") != st]
    if not wrong:
        ok("C4", "8 条 REVIEW 状态逐项符合技术结论", "8/8 符合")
    else:
        bad("C4", "8 条 REVIEW 状态逐项符合技术结论", ",".join(wrong))

    # D. 候选范围总矩阵
    _, scope_rows = parse_table(SCOPE_DOC, "测试编号", ["范围类别", "审议状态", "预期证据", "结论理由"])
    scope_ids = ids(scope_rows)
    expected_scope_ids = EXPECTED_YES + EXPECTED_REVIEW + ["T-452"]
    if not dupes(scope_ids) and set(scope_ids) == set(expected_scope_ids) and len(scope_ids) == 36:
        ok("D1", "候选矩阵编号完整且无重复", "27 YES + 8 REVIEW + T-452 边界说明 = 36")
    else:
        bad("D1", "候选矩阵编号完整且无重复", f"count={len(scope_ids)} dupes={dupes(scope_ids)}")
    bad_scope = []
    empty_scope = []
    for r in scope_rows:
        if r.get("审议状态") not in ALLOWED_STATUS or r.get("范围类别") not in ALLOWED_CATEGORY:
            bad_scope.append(r.get("测试编号"))
        for col in ["测试目的", "数据库对象", "阶段", "真实 PostgreSQL", "前置条件", "未决决策", "预期证据", "结论理由"]:
            if not r.get(col):
                empty_scope.append(r.get("测试编号") + ":" + col)
    if not bad_scope and not empty_scope:
        ok("D2", "候选矩阵状态与字段互斥完整", "36/36 分类合法且字段非空")
    else:
        bad("D2", "候选矩阵状态与字段互斥完整", f"bad={bad_scope} empty={empty_scope}")
    no_in_scope = [r for r in scope_rows if r.get("004 标记") == "NO"]
    if [r["测试编号"] for r in no_in_scope] == ["T-452"] and no_in_scope[0].get("范围类别") == "排除项":
        ok("D3", "417 条 NO 未被自动纳入 B1", "仅 T-452 作为未批准排除边界出现")
    else:
        bad("D3", "417 条 NO 未被自动纳入 B1", [r.get("测试编号") for r in no_in_scope])
    scope_map = {r["测试编号"]: r for r in scope_rows}
    must_categories = {"B1 必须执行（真实 PostgreSQL）", "B1 必须执行（静态检查）"}
    wrong_p3 = [tid for tid in P3_IDS if scope_map.get(tid, {}).get("范围类别") in must_categories or scope_map.get(tid, {}).get("审议状态") == "PROPOSED_MUST"]
    if not wrong_p3 and scope_map.get("T-006", {}).get("范围类别") == "排除项":
        ok("D4", "P3/P1 依赖对象测试未错误归入 B1", "T-006 排除；T-409/T-414~T-418 未列为 B1 MUST")
    else:
        bad("D4", "P3/P1 依赖对象测试未错误归入 B1", f"wrong_p3={wrong_p3}")
    t451 = scope_map.get("T-451", {})
    t452 = scope_map.get("T-452", {})
    if (t451.get("范围类别") == "负责人审议" and t451.get("审议状态") == "PROPOSED_REVIEW" and
            "方案 A 待审议" in t451.get("结论理由", "") + t451.get("未决决策", "")):
        ok("D5", "T-451 保持方案 A 待审议", "未自动升 YES")
    else:
        bad("D5", "T-451 保持方案 A 待审议", t451)
    if (t452.get("范围类别") == "排除项" and t452.get("审议状态") == "PROPOSED_REMOVE" and
            "方案 B 未批准" in t452.get("未决决策", "") + t452.get("结论理由", "")):
        ok("D6", "T-452 保持方案 B 未批准并排除", "未进入 B1 必须范围")
    else:
        bad("D6", "T-452 保持方案 B 未批准并排除", t452)
    status_mismatch = []
    for tid, row in yes_map.items():
        if scope_map.get(tid, {}).get("审议状态") != row.get("审议状态"):
            status_mismatch.append(tid)
    for tid, row in review_map.items():
        if scope_map.get(tid, {}).get("审议状态") != row.get("审议状态"):
            status_mismatch.append(tid)
    if not status_mismatch:
        ok("D7", "审议状态与总矩阵逐项一致", "27 YES + 8 REVIEW 状态一致")
    else:
        bad("D7", "审议状态与总矩阵逐项一致", ",".join(status_mismatch))

    # E. 9 表直接覆盖缺口矩阵
    _, gap_rows = parse_table(GAP_DOC, "表名", ["设计不变量", "现有测试编号", "覆盖类型", "证据位置", "缺口等级", "是否必须补测试", "建议测试方式"])
    gap_tables = [r["表名"] for r in gap_rows]
    if gap_tables == FIRST_BATCH and not dupes(gap_tables):
        ok("E1", "9 张核心表全部出现且无重复", ",".join(FIRST_BATCH))
    else:
        bad("E1", "9 张核心表全部出现且无重复", ",".join(gap_tables))
    gap_map = {r["表名"]: r for r in gap_rows}
    direct_mismatch = []
    for table in FIRST_BATCH:
        actual = len([t for t in tests if table in t.get("direct_tables", [])])
        m = re.search(r"DIRECT=(\d+)", gap_map.get(table, {}).get("覆盖类型", ""))
        parsed = int(m.group(1)) if m else -1
        if parsed != actual:
            direct_mismatch.append(f"{table}:json={actual},doc={parsed}")
    if not direct_mismatch:
        ok("E2", "DIRECT 数量与 004 JSON 逐表一致", "6 表为 0；projects=1；project_teams=2；user_roles=2")
    else:
        bad("E2", "DIRECT 数量与 004 JSON 逐表一致", "；".join(direct_mismatch))
    direct_zero = ["companies", "users", "roles", "permissions", "role_permissions", "project_groups"]
    wrong_zero = []
    for table in direct_zero:
        cell = gap_map.get(table, {})
        if not ("DIRECT=0" in cell.get("覆盖类型", "") and "非 DIRECT" in cell.get("覆盖类型", "")):
            wrong_zero.append(table)
        if cell.get("缺口等级") != "HIGH" or cell.get("是否必须补测试") != "是":
            wrong_zero.append(table + ":处置")
    if not wrong_zero:
        ok("E3", "DIRECT=0 表未将 SHARED/REFERENCE 升级为 DIRECT", "6 表均标记为非 DIRECT 且必须补测")
    else:
        bad("E3", "DIRECT=0 表未将 SHARED/REFERENCE 升级为 DIRECT", ",".join(wrong_zero))
    missing_gap = [r["表名"] for r in gap_rows if any(not r.get(c) for c in ["设计不变量", "现有测试编号", "覆盖类型", "证据位置", "缺口等级", "是否必须补测试", "建议测试方式"])]
    if not missing_gap:
        ok("E4", "9 表矩阵字段完整", "9/9 全部字段非空")
    else:
        bad("E4", "9 表矩阵字段完整", ",".join(missing_gap))
    gap_text = read(GAP_DOC)
    if "NULLS NOT DISTINCT" in gap_text and "SCOPE-OPEN-01" in gap_text and "SCOPE-OPEN-02" in gap_text and "role_id" in gap_text:
        ok("E5", "关键逐表不变量与决策依赖已写入", "user_roles/companies/project_teams 关键依赖存在")
    else:
        bad("E5", "关键逐表不变量与决策依赖已写入", "缺少 NULLS NOT DISTINCT、SCOPE-OPEN 或 role_id")

    # F. 状态边界与决策清单
    total_text = read(TOTAL_DOC)
    required_status = [
        "GD-06 DEFER", "GD-07 HOLD", "Design Gate / G0 HOLD", "B1/B2/B3 NOT AUTHORIZED",
        "ORM/Alembic NOT AUTHORIZED", "数据库 DDL/DML NOT AUTHORIZED", "业务数据库表 0 张",
        "业务 ORM 0", "Alembic 业务迁移 0", "452 条测试全部 NOT TESTED", "项目负责人签署待定",
    ]
    missing_status = [s for s in required_status if s not in total_text]
    if not missing_status:
        ok("F1", "项目状态边界保持", "11 项状态边界均存在")
    else:
        bad("F1", "项目状态边界保持", ",".join(missing_status))
    boundary_lines = ["静态校验 PASS 不代表真实 PostgreSQL 测试通过", "静态校验 PASS 不代表 Design Gate PASS"]
    missing_boundary = [s for s in boundary_lines if s not in total_text]
    if not missing_boundary:
        ok("F2", "静态校验边界声明存在", "不等于 PG PASS，不等于 Design Gate PASS")
    else:
        bad("F2", "静态校验边界声明存在", ",".join(missing_boundary))
    decision_text = read(DECISION_DOC)
    if "负责人最终决定（待填写）" in decision_text and "待填写" in decision_text and "技术建议不是签署" in decision_text:
        ok("F3", "技术建议与负责人决定严格分离", "签署栏为待填写")
    else:
        bad("F3", "技术建议与负责人决定严格分离", "缺少分离声明或待填写栏")

    # G. 文件、历史与 Git 边界
    missing_files = [str(p.relative_to(ROOT)) for p in EXPECTED_FILES if not p.exists() or p.stat().st_size == 0]
    if not missing_files:
        ok("G1", "7 份输入交付文件存在且非空", "7/7；结果文件由本校验器生成")
    else:
        bad("G1", "8 份交付文件存在且非空", ",".join(missing_files))
    rc, out, err = git(["diff", "--quiet", "HEAD", "--"] + HISTORY_PATHS + EXPECTED_ENGINEERING_UNCHANGED)
    if rc == 0:
        ok("G2", "004 原始映射和核心工程文档未修改", "git diff HEAD 无变更")
    else:
        bad("G2", "004 原始映射和核心工程文档未修改", f"rc={rc} out={out} err={err}")
    rc, out, err = git(["diff", "--name-only", "HEAD"])
    if rc == 0 and not out:
        ok("G3", "无已跟踪业务代码或数据库实施修改", "tracked diff 为空")
    else:
        bad("G3", "无已跟踪业务代码或数据库实施修改", f"rc={rc} out={out} err={err}")
    rc, out, err = git(["status", "--porcelain"])
    outside = []
    for line in out.splitlines():
        if len(line) < 4:
            continue
        path = line[3:].strip().strip('"')
        if not path.startswith("docs/audit/20261212/"):
            outside.append(path)
    if rc == 0 and not outside:
        ok("G4", "未跟踪新增文件均位于本轮审计目录", "仅 docs/audit/20261212/")
    else:
        bad("G4", "未跟踪新增文件均位于本轮审计目录", ",".join(outside))
    rc, out, err = git(["rev-parse", "HEAD"])
    if rc == 0 and out == "eee59a313d9349b961f30689f963fd741aa58535":
        ok("G5", "基线提交未改变", out)
    else:
        bad("G5", "基线提交未改变", f"rc={rc} head={out} err={err}")

    now = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    passes = sum(1 for c in CHECKS if c["status"] == "PASS")
    fails = sum(1 for c in CHECKS if c["status"] == "FAIL")
    result = {
        "task": "GD06-B1-CANDIDATE-SCOPE-REVIEW-001",
        "validator": "gd06_b1_scope_review_validator_v1",
        "command": "python " + " ".join(sys.argv),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "os_name": os.name,
        "working_directory": str(Path.cwd()),
        "executed_at_asia_shanghai": now,
        "baseline_commit": "eee59a313d9349b961f30689f963fd741aa58535",
        "source_json": str(JSON4.relative_to(ROOT)).replace("\\", "/"),
        "recomputed_counts": {
            "tests": len(tests),
            "yes": len(yes_from_json),
            "review": len(review_from_json),
            "no": len(no_from_json),
            "yes_real_pg": yes_types.get("真实 PostgreSQL 测试", 0),
            "yes_static": yes_types.get("静态检查", 0),
        },
        "exit_code": 1 if fails else 0,
        "pass_count": passes,
        "fail_count": fails,
        "failure_details": FAILURES,
        "checks": CHECKS,
        "disclaimer": "静态校验只证明文档一致性，不代表真实 PostgreSQL 测试通过，不代表 Design Gate PASS，不代表 B1 已授权。",
    }
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "exit_code": result["exit_code"],
        "pass_count": passes,
        "fail_count": fails,
        "result_file": str(RESULT),
        "failures": FAILURES,
    }, ensure_ascii=False, indent=2))
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
