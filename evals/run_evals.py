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


def dig(obj, path):
    for part in path.split("."):
        obj = obj[part]
    return obj


def run_case(case, required_keys, pillar_keys):
    proc = subprocess.run([sys.executable, CALC] + case["args"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return [f"脚本执行失败: {proc.stderr.strip()[:200]}"]
    data = json.loads(proc.stdout)
    errs = [f"缺少顶层字段 {k}" for k in required_keys if k not in data]
    for name, pillar in data["pillars"].items():
        errs += [f"{name} 柱缺少字段 {k}" for k in pillar_keys if k not in pillar]
    for path, expected in case.get("assert", {}).items():
        actual = dig(data, path)
        if actual != expected:
            errs.append(f"{path} 期望 {expected!r}，实际 {actual!r}")
    return errs


def main():
    spec = json.load(open(CASES, encoding="utf-8"))
    failed = 0
    for case in spec["cases"]:
        errs = run_case(case, spec["schema_required_keys"], spec["pillar_required_keys"])
        if errs:
            failed += 1
            print(f"FAIL  {case['name']}")
            for e in errs:
                print(f"      - {e}")
        else:
            print(f"PASS  {case['name']}")
    total = len(spec["cases"])
    print(f"\n{total - failed}/{total} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())