#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GD-06 452 测试映射静态校验（不执行任何测试、不连接数据库）。

校验项：
1. 映射矩阵恰好 452 条，T-001~T-452 无重复、无缺号、无超范围。
2. 每行 21 个字段无空值，状态全部为 NOT TESTED。
3. Markdown 表格块内列数一致、围栏成对。
4. 矩阵引用的文档路径真实存在。
5. 缺口报告与矩阵的统计对账（阶段合计=452、候选合计=452）。

限制：本脚本只验证编号与字段完整性，不能代替技术审查。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT_DIR = ROOT / "docs" / "audit" / "20261207"
MATRIX = OUT_DIR / "GD06_452_TEST_MAPPING_MATRIX_001.md"
GAP = OUT_DIR / "GD06_452_TEST_COVERAGE_GAP_REPORT_001.md"

errors: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def main() -> int:
    mtext = MATRIX.read_text(encoding="utf-8")
    mlines = mtext.splitlines()
    rows = [l for l in mlines if re.match(r"^\| T-\d{3} ", l)]

    # 1. 编号完整性
    ids = [int(re.match(r"^\| T-(\d{3})", l).group(1)) for l in rows]
    check(len(rows) == 452, f"矩阵行数 {len(rows)} != 452")
    check(len(set(ids)) == 452, "编号有重复")
    missing = [i for i in range(1, 453) if i not in set(ids)]
    check(not missing, f"缺号: {missing}")
    extra = [i for i in ids if i < 1 or i > 452]
    check(not extra, f"超范围: {extra}")

    # 2. 字段完整性（21 字段 => 分隔后 23 段，含首尾空段）
    widths = {len(re.split(r"(?<!\\)\|", l.strip())) for l in rows}
    check(widths == {23}, f"数据行列数集合 {widths} != {{23}}")
    empties = sum(
        1 for l in rows for c in re.split(r"(?<!\\)\|", l.strip())[1:-1] if not c.strip()
    )
    check(empties == 0, f"空单元格 {empties}")
    not_tested = sum(1 for l in rows if "NOT TESTED" in l)
    check(not_tested == 452, f"NOT TESTED 行 {not_tested} != 452")

    # 3. Markdown 结构
    for path in (MATRIX, GAP):
        lines = path.read_text(encoding="utf-8").splitlines()
        fences = sum(1 for l in lines if l.strip().startswith("```"))
        check(fences % 2 == 0, f"{path.name} 围栏不成对: {fences}")
        blocks: list[list[str]] = []
        cur: list[str] = []
        for l in lines:
            if l.strip().startswith("|"):
                cur.append(l)
            elif cur:
                blocks.append(cur)
                cur = []
        if cur:
            blocks.append(cur)
        for b in blocks:
            w = {len(re.split(r"(?<!\\)\|", l.strip())) for l in b}
            check(len(w) == 1, f"{path.name} 表格列数不一致: {b[0][:50]} -> {sorted(w)}")

    # 4. 引用路径存在
    cited = sorted(set(re.findall(r"(docs/[A-Za-z0-9_./\-]+\.md)", mtext)))
    for p in cited:
        check((ROOT / p).exists(), f"引用路径不存在: {p}")

    # 5. 缺口报告对账
    gtext = GAP.read_text(encoding="utf-8")
    stage = dict(
        re.findall(r"^\| (B1|B2|P2|P3|OTHER) \| (\d+) \|", gtext, re.M)
    )
    stage_total = sum(int(v) for v in stage.values())
    check(stage_total == 452, f"阶段合计 {stage_total} != 452: {stage}")
    m = re.search(r"YES=(\d+)；REVIEW=(\d+)；NO=(\d+)", gtext)
    check(bool(m), "缺口报告缺候选统计")
    if m:
        cand_total = sum(int(x) for x in m.groups())
        check(cand_total == 452, f"候选合计 {cand_total} != 452")
    check("PROVISIONAL — NOT APPROVED — NOT FROZEN" in gtext, "缺口报告缺 PROVISIONAL 标记")
    check(mtext.count("NOT TESTED") >= 452, "矩阵 NOT TESTED 标记不足")

    # 6. 结果
    if errors:
        print("VALIDATION FAIL")
        for e in errors:
            print(" -", e)
        return 1
    print("VALIDATION PASS")
    print(f" rows={len(rows)} unique={len(set(ids))} missing=0 empty=0 not_tested={not_tested}")
    print(f" stage_total={stage_total} candidate_total={cand_total} cited_paths={len(cited)}")
    print(" note: 本脚本仅验证编号与字段完整性，不能代替技术审查。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
