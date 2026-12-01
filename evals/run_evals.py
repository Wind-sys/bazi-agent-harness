#!/usr/bin/env python3
"""评测脚本：校验排盘 JSON 的确定性与输出结构完整性。

用法: python3 evals/run_evals.py
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CALC = os.path.join(ROOT, "scripts", "bazi_calculator.py")
CASES = os.path.join(ROOT, "evals", "test_cases.json")
TIAOHOU_MD = os.path.join(ROOT, "references", "tiaohou_table.md")
GAN = "甲乙丙丁戊己庚辛壬癸"


def check_tiaohou_table():
    """调候表须为 10 行（日干）× 12 列（月令），否则脚本取用神会错位。"""
    rows = []
    with open(TIAOHOU_MD, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip().startswith("|"):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells[0] in GAN:
                rows.append(cells)
    errs = []
    if len(rows) != 10:
        errs.append(f"调候表应有 10 行日干，实际 {len(rows)}")
    for cells in rows:
        if len(cells) != 13:
            errs.append(f"调候表 {cells[0]} 行应为 12 列月令，实际 {len(cells) - 1}")
    return errs


def dig(obj, path):
    for part in path.split("."):
        if not isinstance(obj, dict) or part not in obj:
            return None  # 字段缺失与显式 null 等价
        obj = obj[part]
    return obj


def run_case(case, required_keys, pillar_keys, month_count):
    proc = subprocess.run([sys.executable, CALC] + case["args"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return [f"脚本执行失败: {proc.stderr.strip()[:200]}"]
    data = json.loads(proc.stdout)
    errs = [f"缺少顶层字段 {k}" for k in required_keys if k not in data]
    for name, pillar in data["pillars"].items():
        errs += [f"{name} 柱缺少字段 {k}" for k in pillar_keys if k not in pillar]
    months = data.get("liunian", {}).get("months", [])
    if len(months) != month_count:
        errs.append(f"流月数量应为 {month_count}，实际 {len(months)}")
    for path, expected in case.get("assert", {}).items():
        actual = dig(data, path)
        if actual != expected:
            errs.append(f"{path} 期望 {expected!r}，实际 {actual!r}")
    return errs


def main():
    spec = json.load(open(CASES, encoding="utf-8"))
    failed = 0
    for case in spec["cases"]:
        errs = run_case(case, spec["schema_required_keys"],
                        spec["pillar_required_keys"], spec.get("liunian_month_count", 12))
        if errs:
            failed += 1
            print(f"FAIL  {case['name']}")
            for e in errs:
                print(f"      - {e}")
        else:
            print(f"PASS  {case['name']}")
    total = len(spec["cases"])
    print(f"\n{total - failed}/{total} 通过")
    table_errs = check_tiaohou_table()
    if table_errs:
        failed += 1
        print("FAIL  调候表结构")
        for e in table_errs:
            print(f"      - {e}")
    else:
        print("PASS  调候表结构（10 行 × 12 列）")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())