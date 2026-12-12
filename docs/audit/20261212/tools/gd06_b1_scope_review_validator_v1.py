#!/usr/bin/env python3
"""GD06 B1 候选范围静态校验器 v1（含 T-013 测试性质拆分语义检查）。"""
from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
OUT_DIR = TOOLS_DIR.parent
AUDIT07 = OUT_DIR.parent / "20261207"
ROOT = AUDIT07.parents[2]

SCOPE_REPORT = OUT_DIR / "GD06_B1_CANDIDATE_SCOPE_REVIEW_001.md"
YES_REVIEW = OUT_DIR / "GD06_B1_27_YES_TESTS_REVIEW_001.md"
REVIEW_DISPOSITION = OUT_DIR / "GD06_B1_8_REVIEW_TESTS_DISPOSITION_001.md"
GAP_REVIEW = OUT_DIR / "GD06_FIRST_9_TABLE_DIRECT_COVERAGE_GAP_REVIEW_001.md"
SCOPE_MATRIX = OUT_DIR / "GD06_B1_CANDIDATE_TEST_SCOPE_MATRIX_001.md"
DECISION_CHECKLIST = OUT_DIR / "GD06_B1_CANDIDATE_DECISION_CHECKLIST_001.md"
MAPPED_JSON = AUDIT07 / "tools" / "gd06_tests_mapped_004.json"
PLAN = ROOT / "docs" / "engineering" / "P0_B_DESIGN_REVIEW_TEST_PLAN.md"
DATA_DICTIONARY = ROOT / "docs" / "engineering" / "05_DATA_DICTIONARY.md"
DATABASE_DESIGN = ROOT / "docs" / "engineering" / "04_DATABASE_DESIGN.md"
RESULT_JSON = TOOLS_DIR / "gd06_b1_scope_review_validator_v1_result.json"

PREVIOUS_BASELINE = "eee59a313d9349b961f30689f963fd741aa58535"
SCOPE_REVIEW_BASELINE = "8c0cedfa32e5646784c03399a41467a3659113d1"
FIX_TASK = "GD06-B1-CANDIDATE-SCOPE-REVIEW-FIX-002"
FIX_TASK_BASE = "52f604639163606cfd279099bd40511ee4a49f26"
CURRENT_BASELINE = SCOPE_REVIEW_BASELINE
FIX_TASK_EXECUTED_AT = "2026-12-12T17:36:05+08:00"
FIX003_EXECUTED_AT = "2026-12-12T17:47:37+08:00"
EXPECTED_BASELINE_FIELDS = {
    "scope_review_baseline": SCOPE_REVIEW_BASELINE,
    "fix_task": FIX_TASK,
    "fix_task_base": FIX_TASK_BASE,
}
EXPECTED_TOTAL_CHECKS = 58
EXPECTED_PASS = 58
EXPECTED_FAIL = 0
EXPECTED_AG_CHECKS = (
    "A1", "A2", "A3", "A4", "A5", "A6", "A7",
    "B1", "B2", "B3", "B4", "B5", "B6", "B7", "B8",
    "C1", "C2", "C3", "C4", "C5",
    "D1", "D2", "D3",
    "D4-T-409", "D4-T-416", "D4-T-417", "D4-T-418",
    "D5", "D6",
    "E1", "E2", "E3", "E4",
    "F1", "F2", "F3", "F4",
    "G1", "G2", "G3", "G4", "G5",
)
EXPECTED_H_CHECKS = tuple(f"H{i}" for i in range(1, 17))

REVIEW_IDS = {"T-006", "T-409", "T-414", "T-415", "T-416", "T-417", "T-418", "T-451"}
TABLES_9 = {
    "companies",
    "users",
    "roles",
    "permissions",
    "role_permissions",
    "project_groups",
    "projects",
    "project_teams",
    "user_roles",
}
EXPECTED_STATUS_COUNTS = {
    "PROPOSED_MUST": 21,
    "PROPOSED_CONDITIONAL": 3,
    "PROPOSED_SPLIT": 3,
}
EXPECTED_SPLIT_IDS = {"T-013", "T-014", "T-399"}
EXPECTED_MATRIX_SPLIT_IDS = {
    "T-013",
    "T-014",
    "T-399",
    "T-409",
    "T-416",
    "T-417",
    "T-418",
}
REQUIRED_STATUS = {
    "GD-06": "DEFER",
    "GD-07": "HOLD",
    "Design Gate / G0": "HOLD",
    "B1/B2/B3": "NOT AUTHORIZED",
    "ORM/Alembic": "NOT AUTHORIZED",
    "数据库 DDL/DML": "NOT AUTHORIZED",
    "业务数据库表": "0",
    "业务 ORM": "0",
    "Alembic 业务迁移": "0",
    "452 条测试": "NOT TESTED",
    "项目负责人签署": "待定",
}

PASS = 0
FAIL = 0
FAILURES: list[dict[str, str]] = []
CHECKS: list[str] = []


def ok(check_id: str, detail: str) -> None:
    global PASS
    PASS += 1
    CHECKS.append(check_id)
    print(f"PASS [{check_id}] {detail}")


def bad(check_id: str, detail: str) -> None:
    global FAIL
    FAIL += 1
    FAILURES.append({"check": check_id, "detail": detail})
    print(f"FAIL [{check_id}] {detail}")


def check(check_id: str, condition: bool, detail: str) -> None:
    if condition:
        ok(check_id, detail)
    else:
        bad(check_id, detail)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def upsert_execution_time(text: str, executed_at: str) -> str:
    replacement = f"- 本次 FIX-004 执行时间：`{executed_at}`。"
    pattern = re.compile(r"(?m)^- 本次 FIX-004 执行时间：`[^`]*`。$")
    if pattern.search(text):
        return pattern.sub(replacement, text, count=1)
    return text.rstrip() + "\n" + replacement + "\n"


def report_field_value(text: str, field: str) -> str | None:
    pattern = re.compile(r"(?m)^- `" + re.escape(field) + r"`：`([^`]+)`")
    match = pattern.search(text)
    return match.group(1).strip() if match else None


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_table(path: Path, first_header: str, required: list[str]) -> dict[str, dict[str, str]]:
    headers: list[str] | None = None
    rows: dict[str, dict[str, str]] = {}
    for line in read(path).splitlines():
        if not line.strip().startswith("|"):
            if headers is not None:
                headers = None
            continue
        cells = split_row(line)
        if headers is None:
            if cells and cells[0] == first_header and all(col in cells for col in required):
                headers = cells
            continue
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        if len(cells) < len(headers):
            continue
        key = cells[0]
        if key in rows:
            bad("P1", f"重复表格行：{path.name} {key}")
        rows[key] = {headers[i]: cells[i] for i in range(len(headers))}
    return rows


def near_count(text: str, label: str, value: int) -> bool:
    pattern = rf"{re.escape(label)}[^\d]{{0,20}}{value}|{value}[^\d]{{0,20}}{re.escape(label)}"
    return re.search(pattern, text) is not None


def has_positive_claim(text: str, phrase: str) -> bool:
    for match in re.finditer(re.escape(phrase), text):
        prefix = text[max(0, match.start() - 24) : match.start()]
        if any(neg in prefix for neg in ("不代表", "不表示", "不等于", "不得", "禁止", "未", "不")):
            continue
        return True
    return False


def main() -> int:
    data = json.loads(read(MAPPED_JSON))["tests"]
    by_id = {item["id"]: item for item in data}
    all_ids = set(by_id)
    expected_ids = {f"T-{i:03d}" for i in range(1, 453)}

    executed_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    total_text = upsert_execution_time(read(SCOPE_REPORT), executed_at)
    yes_text = read(YES_REVIEW)
    review_text = read(REVIEW_DISPOSITION)
    gap_text = read(GAP_REVIEW)
    matrix_text = read(SCOPE_MATRIX)
    decision_text = read(DECISION_CHECKLIST)
    plan_text = read(PLAN)
    dd_text = read(DATA_DICTIONARY)
    dbd_text = read(DATABASE_DESIGN)

    yes_rows = parse_table(
        YES_REVIEW,
        "测试编号",
        ["004 原始标记", "审议状态", "原始断言摘要", "未决决策", "证据位置", "审议理由"],
    )
    scope_rows = parse_table(
        SCOPE_MATRIX,
        "测试编号",
        ["004 标记", "审议状态", "范围类别", "真实 PostgreSQL", "前置条件", "未决决策", "预期证据", "结论理由"],
    )
    decision_rows = parse_table(
        DECISION_CHECKLIST,
        "编号",
        ["事项", "技术建议", "负责人最终决定（待填写）", "签署（待填写）", "日期（待填写）"],
    )
    subitems = parse_table(
        SCOPE_MATRIX,
        "子项标识",
        [
            "关联原编号",
            "测试性质",
            "004 编号关系",
            "need_pg",
            "前置条件",
            "预期证据",
            "授权要求",
            "范围结论",
        ],
    )

    # 原有 A~G 组校验（保留 33 项；G2/G3/G5 按本轮审计边界重新表达）
    check("A1", len(data) == 452, "004 JSON 共 452 条测试")
    check("A2", all_ids == expected_ids, "T-001 至 T-452 编号连续、无缺失、无重复")
    candidate_ids = {tid for tid, item in by_id.items() if item.get("b1_candidate") == "YES"}
    review_ids = {tid for tid, item in by_id.items() if item.get("b1_candidate") == "REVIEW"}
    no_ids = {tid for tid, item in by_id.items() if item.get("b1_candidate") == "NO"}
    check("A3", len(candidate_ids) == 27, "YES=27")
    check("A4", review_ids == REVIEW_IDS, "REVIEW 清单与 8 条一致")
    check(
        "A5",
        all(item.get("exec_status") == "NOT TESTED" for item in data),
        "452 条全部 NOT TESTED",
    )
    check("A6", len(no_ids) == 417, "NO=417")
    check(
        "A7",
        sum(1 for tid in candidate_ids if by_id[tid]["need_pg"] == "YES") == 23
        and sum(1 for tid in candidate_ids if by_id[tid]["test_type"] == "静态检查") == 4,
        "004 原映射的 27 条 YES 中 PG/静态数量未改变（23/4）",
    )

    check("B1", len(yes_rows) == 27, "27 条 YES 全部逐条审议")
    check("B2", set(yes_rows) == candidate_ids, "YES 审议编号与 004 JSON 完全一致")
    check(
        "B3",
        all(
            all(row.get(col, "") for col in ("审议状态", "证据位置", "审议理由", "未决决策"))
            for row in yes_rows.values()
        ),
        "每条 YES 均有处置状态、证据、理由和未决决策",
    )
    statuses = Counter(row["审议状态"] for row in yes_rows.values())
    split_ids = {
        tid for tid, row in yes_rows.items() if row["审议状态"] == "PROPOSED_SPLIT"
    }
    check(
        "B4",
        {"T-014", "T-399"} <= split_ids and "T-013" in split_ids,
        "原有 PROPOSED_SPLIT 基础检查仍成立（T-013、T-014、T-399）",
    )
    check(
        "B5",
        all("T-013-PG" not in tid for tid in yes_rows),
        "T-013 子项未混入 27 条正式编号审议表",
    )
    check(
        "B6",
        statuses["PROPOSED_CONDITIONAL"] == 3
        and {tid for tid, row in yes_rows.items() if row["审议状态"] == "PROPOSED_CONDITIONAL"}
        == {"T-026", "T-251", "T-398"},
        "PROPOSED_CONDITIONAL=3 且编号正确",
    )
    check(
        "B7",
        "PROPOSED_SPLIT" in scope_rows["T-014"]["审议状态"]
        and "P1" in scope_rows["T-014"]["数据库对象"]
        and "SCOPE-OPEN-05" in scope_rows["T-014"]["未决决策"],
        "T-014 跨阶段拆分边界保留",
    )
    check(
        "B8",
        any("PROPOSED_SPLIT" in line for line in review_text.splitlines() if line.strip().startswith("| T-"))
        and "T-451" in review_text
        and "T-452" in matrix_text,
        "8 条 REVIEW 处置文件仍覆盖拆分边界与 A/B 方案",
    )

    check("C1", all(table in gap_text for table in TABLES_9), "9 张表全部出现在覆盖缺口报告")
    check(
        "C2",
        all(table in matrix_text or table in gap_text for table in TABLES_9),
        "9 张表全部出现在候选矩阵或覆盖缺口报告",
    )
    check(
        "C3",
        "DIRECT" in gap_text and "SHARED" in gap_text and "REFERENCE" in gap_text,
        "DIRECT/SHARED/REFERENCE 三类覆盖口径均保留",
    )
    check(
        "C4",
        "不得升级为 DIRECT" in gap_text
        and "不等于运行时 DIRECT" in gap_text
        and "不能计入 DIRECT" in gap_text,
        "覆盖口径禁止自动升级声明保留",
    )
    check(
        "C5",
        "T-451" in matrix_text and "T-452" in matrix_text,
        "T-451/T-452 边界说明保留在候选矩阵",
    )

    check("D1", len(scope_rows) == 36, "候选矩阵主表 36 条（27 YES + 8 REVIEW + T-452）")
    pg_must = [
        tid
        for tid, row in scope_rows.items()
        if row["范围类别"] == "B1 必须执行（真实 PostgreSQL）" and row["真实 PostgreSQL"] == "YES"
    ]
    check("D2", len(pg_must) == 21, "B1 真实 PostgreSQL 必须候选 21 条")
    static_must = [
        tid for tid, row in scope_rows.items() if row["范围类别"] == "B1 必须执行（静态检查）"
    ]
    check("D3", len(static_must) == 0, "T-013 原编号不再作为静态 MUST 进入矩阵")
    for phase_item in ("T-409", "T-416", "T-417", "T-418"):
        check(
            f"D4-{phase_item}",
            "拆分" in scope_rows[phase_item]["范围类别"],
            f"{phase_item} 仍标记为拆分测试",
        )
    check(
        "D5",
        "PROPOSED_REMOVE" == scope_rows["T-452"]["审议状态"]
        and "方案 B 未批准" in scope_rows["T-452"]["未决决策"],
        "T-452 仍为方案 B 未批准排除项",
    )
    check(
        "D6",
        "PROPOSED_REVIEW" == scope_rows["T-451"]["审议状态"]
        and "方案 A" in scope_rows["T-451"]["测试目的"],
        "T-451 仍为方案 A 待审议候选",
    )

    check(
        "E1",
        all(
            tid in scope_rows
            for tid in ("T-006", "T-409", "T-414", "T-415", "T-416", "T-417", "T-418", "T-451")
        ),
        "8 条 REVIEW 全部在候选矩阵有处置",
    )
    check(
        "E2",
        all(
            "P1" in scope_rows["T-006"]["数据库对象"]
            and "P3" not in scope_rows["T-006"]["数据库对象"]
            for _ in [0]
        ),
        "T-006 仍按 P1 对象排除，不进入首批 9 表 DIRECT",
    )
    check(
        "E3",
        all("PD-15" in scope_rows[tid]["未决决策"] for tid in ("T-409", "T-414", "T-415", "T-416", "T-417", "T-418")),
        "P3 调拨依赖测试保留 PD-15 未签署边界",
    )
    check(
        "E4",
        all(
            "PROPOSED_SPLIT" in line or "PROPOSED_REMOVE" in line or "PROPOSED_REVIEW" in line
            for line in review_text.splitlines()
            if line.strip().startswith("| T-")
        ),
        "8 条 REVIEW 均有明确处置状态",
    )

    check("F1", all(label in decision_text and status in decision_text for label, status in REQUIRED_STATUS.items()), "状态边界表完整保留")
    check(
        "F2",
        all(
            decision_rows[tid]["负责人最终决定（待填写）"] == "待填写"
            and decision_rows[tid]["签署（待填写）"] == "待填写"
            and decision_rows[tid]["日期（待填写）"] == "待填写"
            for tid in decision_rows
        ),
        "负责人决定/签署/日期全部留空",
    )
    check(
        "F3",
        "D-13" in decision_rows and "T-013 拆分审议决定" in decision_rows["D-13"]["事项"],
        "决策清单新增 T-013 拆分审议事项",
    )
    check(
        "F4",
        "本轮产物是候选范围建议，不是 B1 授权" in decision_text,
        "决策清单声明不构成 B1 授权",
    )

    baseline_dir_changes = git("diff", "--name-only", "HEAD", "--", "docs/audit/20261207", "docs/engineering")
    check("G1", not baseline_dir_changes, "未修改 004 映射及核心工程文档")
    tracked_changes = [line for line in git("diff", "--name-only", "HEAD").splitlines() if line]
    check(
        "G2",
        all(line.startswith("docs/audit/20261212/") for line in tracked_changes),
        "已跟踪改动仅限本轮审计产物目录",
    )
    untracked = [line for line in git("ls-files", "--others", "--exclude-standard").splitlines() if line]
    check("G3", all(line.startswith("docs/audit/20261212/") for line in untracked), "未跟踪文件仅限本轮审计产物目录")
    head_history = git("rev-list", "HEAD").splitlines()
    origin_history = git("rev-list", "origin/main").splitlines()
    check(
        "G4",
        all(
            baseline in head_history
            for baseline in (PREVIOUS_BASELINE, SCOPE_REVIEW_BASELINE, FIX_TASK_BASE)
        )
        and all(
            baseline in origin_history for baseline in (SCOPE_REVIEW_BASELINE, FIX_TASK_BASE)
        ),
        "HEAD 与 origin/main 均保留历史审议基线与 FIX-002 执行前基线",
    )
    check(
        "G5",
        all(
            baseline in total_text
            for baseline in (PREVIOUS_BASELINE, SCOPE_REVIEW_BASELINE, FIX_TASK_BASE)
        )
        and "scope_review_baseline" in total_text
        and "fix_task_base" in total_text,
        "总报告同时保留上一轮基线、历史审议基线与 FIX-002 执行前基线",
    )

    # 本轮新增 H 组：T-013 测试性质与状态边界语义检查
    t013 = by_id["T-013"]
    check(
        "H1",
        "（DDL 静态核验 + 空库建表成功）" in plan_text
        and all(word in t013["assertion"] for word in ("DDL 静态核验", "空库建表成功"))
        and all(word in yes_rows["T-013"]["原始断言摘要"] for word in ("DDL 静态核验", "空库建表成功")),
        "T-013 原始断言同时包含 DDL 静态核验与空库建表成功",
    )
    check(
        "H2",
        yes_rows["T-013"]["审议状态"] == "PROPOSED_SPLIT"
        and scope_rows["T-013"]["审议状态"] == "PROPOSED_SPLIT"
        and scope_rows["T-013"]["范围类别"] == "拆分测试"
        and "不再列为静态 MUST" in scope_rows["T-013"]["结论理由"],
        "T-013 父项在审议表与矩阵中均为 PROPOSED_SPLIT",
    )
    static = subitems.get("T-013-STATIC", {})
    check(
        "H3",
        static.get("关联原编号") == "T-013"
        and "静态检查" in static.get("测试性质", "")
        and static.get("need_pg") == "NO"
        and "B1 静态门禁授权" in static.get("前置条件", "")
        and "DDL 静态核验报告" in static.get("预期证据", "")
        and "设计文档一致性" in static.get("预期证据", "")
        and "NULLS NOT DISTINCT" in static.get("预期证据", "")
        and "不得提供真实 PG PASS 证据" in static.get("预期证据", "")
        and "不得宣称空库建表成功" in static.get("授权要求", ""),
        "T-013-STATIC 明确为静态检查且无真实 PG 证据/空库建表成功宣称",
    )
    pg = subitems.get("T-013-PG", {})
    check(
        "H4",
        pg.get("关联原编号") == "T-013"
        and "真实 PostgreSQL 测试" in pg.get("测试性质", "")
        and "PostgreSQL 16" in pg.get("前置条件", "")
        and pg.get("need_pg") == "YES"
        and all(
            word in pg.get("预期证据", "")
            for word in ("PostgreSQL 版本", "建表命令", "执行输出", "错误信息", "退出码", "数据库结构证据")
        ),
        "T-013-PG 明确为真实 PostgreSQL 16 测试并列明完整证据",
    )
    check(
        "H5",
        "B1 静态门禁授权" in static.get("前置条件", "")
        and "不需要真实 PostgreSQL 执行" in static.get("授权要求", "")
        and "B1 与数据库实施授权" in pg.get("前置条件", "")
        and "B1 和数据库实施授权" in pg.get("授权要求", "")
        and "本轮禁止创建测试数据库、执行 DDL 或连接真实数据库" in pg.get("授权要求", ""),
        "两个子项分别列明授权前置条件，PG 子项本轮禁止执行",
    )
    check(
        "H6",
        all(
            sub_id not in all_ids
            and sub_id not in yes_rows
            and sub_id not in scope_rows
            and "非新增正式测试编号" in row.get("004 编号关系", "")
            and "不计入 452" in row.get("004 编号关系", "")
            for sub_id, row in subitems.items()
        )
        and len(subitems) == 2,
        "两个子项均不是正式 452/27 测试编号",
    )
    check(
        "H7",
        pg.get("need_pg") == "YES" and "need_pg=NO" not in pg.get("测试性质", ""),
        "T-013-PG 未被误标为 need_pg=NO",
    )
    check(
        "H8",
        t013["id"] == "T-013"
        and t013["plan_row_id"] == "T-13"
        and t013["assertion"] == "每个 FK 的目标唯一键存在（DDL 静态核验 + 空库建表成功）"
        and t013["need_pg"] == "NO"
        and t013["test_type"] == "静态检查"
        and t013["b1_candidate"] == "YES",
        "004 JSON 中 T-013 原编号记录未被修改",
    )
    check(
        "H9",
        statuses["PROPOSED_MUST"] == EXPECTED_STATUS_COUNTS["PROPOSED_MUST"]
        and statuses["PROPOSED_CONDITIONAL"] == EXPECTED_STATUS_COUNTS["PROPOSED_CONDITIONAL"]
        and statuses["PROPOSED_SPLIT"] == EXPECTED_STATUS_COUNTS["PROPOSED_SPLIT"]
        and sum(statuses.values()) == 27
        and {
            tid for tid, row in yes_rows.items() if row["审议状态"] == "PROPOSED_SPLIT"
        } == EXPECTED_SPLIT_IDS,
        "27 条 YES 分类为 MUST=21、CONDITIONAL=3、SPLIT=3（T-013/T-014/T-399）",
    )
    check(
        "H10",
        len(data) == 452
        and all_ids == expected_ids
        and all(item["exec_status"] == "NOT TESTED" for item in data)
        and "452 条测试全部 NOT TESTED" in total_text
        and "452 条测试 | 全部 NOT TESTED" in decision_text,
        "原始 452 条映射仍全部 NOT TESTED",
    )
    check(
        "H11",
        all(
            near_count(text, label, value)
            for text in (total_text, yes_text, matrix_text, decision_text)
            for label, value in EXPECTED_STATUS_COUNTS.items()
        ),
        "总报告/27 条审议表/范围矩阵/决策清单统计一致",
    )
    dd_scope = dd_text.split("### 3.6 project_teams", 1)[1].split("### 3.6.1", 1)[0]
    dbd_scope = dbd_text.split("### 6.5 复合外键完整清单", 1)[1]
    check(
        "H12",
        "- 字段：" in dd_scope
        and "role_id" not in dd_scope
        and "role_id" in dbd_scope
        and "role_id" in yes_rows["T-026"]["未决决策"]
        and "role_id" in scope_rows["T-026"]["前置条件"]
        and "project_teams.role_id 文档不一致" in decision_text
        and "项目角色撤销依赖 role_id" in total_text,
        "T-026 的 project_teams.role_id 设计阻断仍保留",
    )
    check(
        "H13",
        scope_rows["T-451"]["审议状态"] == "PROPOSED_REVIEW"
        and "方案 A" in scope_rows["T-451"]["测试目的"]
        and "不自动升 YES" in decision_rows["D-07"]["技术建议"]
        and scope_rows["T-452"]["审议状态"] == "PROPOSED_REMOVE"
        and "方案 B 未批准" in scope_rows["T-452"]["未决决策"]
        and "方案 B 未批准" in decision_rows["D-08"]["技术建议"],
        "T-451 方案 A 与 T-452 方案 B 状态边界未改变",
    )
    check(
        "H14",
        all(label in total_text and status in total_text for label, status in REQUIRED_STATUS.items())
        and all(label in decision_text and status in decision_text for label, status in REQUIRED_STATUS.items())
        and not any(
            has_positive_claim(text, phrase)
            for text in (total_text, yes_text, matrix_text, decision_text)
            for phrase in ("B1 AUTHORIZED", "B1 已授权", "DDL 已执行", "已创建测试数据库", "空库建表成功证据已保存")
        ),
        "项目授权状态未改变且无真实执行宣称",
    )

    matrix_split_ids = {
        tid for tid, row in scope_rows.items() if row["审议状态"] == "PROPOSED_SPLIT"
    }
    matrix_yes_split_ids = matrix_split_ids & candidate_ids
    matrix_review_split_ids = matrix_split_ids & review_ids
    summary_match = re.search(r"拆分测试[：:]\s*(\d+)\s*条（([^）]+)）", matrix_text)
    summary_split_ids = (
        set(re.findall(r"T-\d{3}", summary_match.group(2))) if summary_match else set()
    )
    stale_split_count = any(
        re.search(r"拆分测试[：:]\s*6\s*条", text)
        for text in (total_text, yes_text, review_text, gap_text, matrix_text, decision_text)
    )
    check(
        "H15",
        len(scope_rows) == 36
        and len(matrix_split_ids) == 7
        and matrix_split_ids == EXPECTED_MATRIX_SPLIT_IDS
        and len(split_ids) == 3
        and split_ids == EXPECTED_SPLIT_IDS
        and matrix_yes_split_ids == split_ids
        and matrix_review_split_ids == {"T-409", "T-416", "T-417", "T-418"}
        and not (matrix_review_split_ids & candidate_ids)
        and all(tid in review_ids for tid in matrix_review_split_ids)
        and summary_match is not None
        and int(summary_match.group(1)) == 7
        and summary_split_ids == EXPECTED_MATRIX_SPLIT_IDS
        and not stale_split_count,
        "36 条主矩阵拆分测试=7 且 27 条 YES 拆分=3；4 条 REVIEW 拆分不混入 YES，汇总编号与实际分类一致",
    )

    baseline_fields = {
        "scope_review_baseline": SCOPE_REVIEW_BASELINE,
        "fix_task": FIX_TASK,
        "fix_task_base": FIX_TASK_BASE,
    }

    def build_result() -> dict:
        return {
            "validator": RESULT_JSON.name,
            **baseline_fields,
            "previous_baseline": PREVIOUS_BASELINE,
            "command": "python " + " ".join(sys.argv),
            "python_version": sys.version.replace("\n", " "),
            "python_executable": sys.executable,
            "environment": f"{platform.platform()} {platform.system()}",
            "working_directory": str(ROOT),
            "executed_at": executed_at,
            "exit_code": 1 if FAIL else 0,
            "PASS": PASS,
            "FAIL": FAIL,
            "failures": FAILURES,
            "checks": list(CHECKS),
            "notes": [
                "静态校验只证明文件、编号、分类、状态与 T-013 测试性质拆分声明一致。",
                "静态校验 PASS 不代表真实 PostgreSQL 测试通过，不代表 Design Gate PASS，不代表 B1 已授权。",
                "T-013-STATIC 与 T-013-PG 仅为内部子项标识，不是正式测试编号，不进入 452 或 27 条统计。",
            ],
        }

    expected_check_ids = list(EXPECTED_AG_CHECKS) + list(EXPECTED_H_CHECKS)
    expected_total_checks = len(expected_check_ids)
    planned_checks = list(CHECKS) + ["H16"]
    planned_pass = PASS + 1
    planned_fail = FAIL

    report_history_ok = (
        "H1–H15" in total_text
        and "57 项" in total_text
        and "PASS=57" in total_text
        and "FAIL=0" in total_text
        and f"FIX-002 校验执行时间：`{FIX_TASK_EXECUTED_AT}`" in total_text
    )
    report_current_ok = (
        "H1–H16" in total_text
        and "58 项" in total_text
        and "PASS=58" in total_text
        and "FAIL=0" in total_text
        and "FIX-003 当前执行结果" in total_text
        and f"FIX-003 当前执行结果：退出码 `0`；PASS=58；FAIL=0；执行时间 `{FIX003_EXECUTED_AT}`" in total_text
        and f"本次 FIX-004 执行时间：`{executed_at}`" in total_text
    )
    report_baseline_ok = (
        all(
            report_field_value(total_text, field) == value
            for field, value in baseline_fields.items()
        )
        and report_field_value(total_text, "previous_baseline") == PREVIOUS_BASELINE
    )
    final_expectation_ok = (
        expected_total_checks == EXPECTED_TOTAL_CHECKS
        and EXPECTED_PASS == EXPECTED_TOTAL_CHECKS - EXPECTED_FAIL
        and EXPECTED_FAIL == 0
        and planned_checks == expected_check_ids
        and planned_pass == EXPECTED_PASS
        and planned_fail == EXPECTED_FAIL
        and len(planned_checks) == planned_pass + planned_fail
        and set(EXPECTED_AG_CHECKS).issubset(planned_checks)
        and all(check_id in planned_checks for check_id in EXPECTED_H_CHECKS)
        and PASS == EXPECTED_PASS - 1
        and FAIL == EXPECTED_FAIL
        and "H16" not in CHECKS
        and baseline_fields == EXPECTED_BASELINE_FIELDS
    )
    stale_ok = (
        not any(
            re.search(pattern, total_text)
            for pattern in (r"PASS\s*=\s*56", r"合计\s*56\s*项", r"H1[–-]H14")
        )
        and planned_pass != 56
    )
    check(
        "H16",
        report_history_ok
        and report_current_ok
        and report_baseline_ok
        and final_expectation_ok
        and stale_ok,
        "FIX-002 57 项历史结果、三类基线实际值、FIX-004 最终 58 项预期与 A1–H16 完整性均通过",
    )

    result = build_result()
    RESULT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    SCOPE_REPORT.write_text(total_text, encoding="utf-8")

    post_failures: list[str] = []
    disk_result = json.loads(read(RESULT_JSON))
    disk_checks = disk_result.get("checks")
    if not isinstance(disk_checks, list):
        post_failures.append("checks 字段不是列表")
    else:
        if len(disk_checks) != EXPECTED_TOTAL_CHECKS:
            post_failures.append(f"checks 数量={len(disk_checks)}，预期 {EXPECTED_TOTAL_CHECKS}")
        if len(disk_checks) != disk_result.get("PASS", -1) + disk_result.get("FAIL", -1):
            post_failures.append("checks 数量与 PASS+FAIL 不一致")
        if not set(EXPECTED_AG_CHECKS).issubset(disk_checks):
            post_failures.append("A–G 原有检查项缺失")
        if not all(check_id in disk_checks for check_id in EXPECTED_H_CHECKS):
            post_failures.append("H1–H16 未全部存在")
    if disk_result.get("PASS") != EXPECTED_PASS:
        post_failures.append(f"PASS={disk_result.get('PASS')}，预期 {EXPECTED_PASS}")
    if disk_result.get("FAIL") != EXPECTED_FAIL:
        post_failures.append(f"FAIL={disk_result.get('FAIL')}，预期 {EXPECTED_FAIL}")
    if disk_result.get("exit_code") != 0:
        post_failures.append(f"exit_code={disk_result.get('exit_code')}，预期 0")
    if disk_result.get("failures") != []:
        post_failures.append("failures 非空")
    if disk_result.get("executed_at") != executed_at:
        post_failures.append("最终 JSON 执行时间不等于本轮实际执行时间")
    for field, value in EXPECTED_BASELINE_FIELDS.items():
        if disk_result.get(field) != value:
            post_failures.append(f"JSON {field} 值错误")
    if disk_result.get("previous_baseline") != PREVIOUS_BASELINE:
        post_failures.append("JSON previous_baseline 值错误")

    report_after = read(SCOPE_REPORT)
    for field, value in EXPECTED_BASELINE_FIELDS.items():
        if report_field_value(report_after, field) != value:
            post_failures.append(f"总报告 {field} 名称或值错误")
    if report_field_value(report_after, "previous_baseline") != PREVIOUS_BASELINE:
        post_failures.append("总报告 previous_baseline 名称或值错误")
    if f"本次 FIX-004 执行时间：`{disk_result.get('executed_at')}`" not in report_after:
        post_failures.append("总报告 FIX-004 执行时间与最终 JSON 不一致")

    if post_failures:
        result["exit_code"] = 1
        result["post_verification"] = {"status": "FAIL", "failures": post_failures}
        RESULT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("RESULT POST_VERIFY_FAIL " + "; ".join(post_failures))
        return 1

    print(
        f"RESULT POST_VERIFY=PASS exit_code=0 PASS={disk_result['PASS']} "
        f"FAIL={disk_result['FAIL']} checks={len(disk_checks)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
