#!/usr/bin/env python3
"""离线自检：不联网跑通 S2→S12 的脚本链路，验证接线与契约没有被改坏。

用法：
    python3 scripts/as_selftest.py [--keep]

会在临时目录里造一份 plan、样例检索输出、样例证据，依次调用 as_route /
as_query_build / as_parse / as_evidence / as_report，并断言产物存在且引用可解析。
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
PY = sys.executable

PLAN = {
    "topic": "离线自检样例", "locale": "zh-CN",
    "intents": [
        {"id": "q1", "question": "AnySearch 支持哪些垂直领域"},
        {"id": "q2", "question": "AAPL 股价", "entity": "AAPL",
         "params": {"type": "stock", "symbol": "AAPL", "market": "US"}},
    ],
}

RAW = """## Query 1: AnySearch 支持哪些垂直领域

## Search Results (2 results, 800ms)

### 1. AnySearch Docs
- **URL**: https://anysearch.com/docs
- AnySearch 覆盖 finance、academic、legal、health、code 等多个垂直域。

### 2. 二手转述稿
- **URL**: https://example.com/blog/anysearch?utm_source=x
- 据官方介绍，AnySearch 提供垂直检索能力。

## Query 2: AAPL 股价

## Search Results (1 results, 900ms)

### 1. Apple Inc. (AAPL)
- **URL**: https://site.financialmodelingprep.com/?ref=quote-AAPL
- Price: 342.56
"""


def run(args, cwd):
    p = subprocess.run([PY] + args, cwd=cwd, capture_output=True, text=True)
    print(f"$ {' '.join(args[:2])} … exit={p.returncode}")
    if p.returncode != 0:
        print(p.stdout[-800:], p.stderr[-800:])
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="as-selftest-"))
    work = tmp / "work"
    (work / "raw").mkdir(parents=True)
    (work / "subdomains").mkdir()
    (tmp / "out").mkdir()
    (work / "plan.json").write_text(json.dumps(PLAN, ensure_ascii=False), encoding="utf-8")
    (work / "raw" / "batch1.md").write_text(RAW, encoding="utf-8")

    checks = []
    run([str(SKILL / "scripts/as_route.py"), "--plan", "work/plan.json"], tmp)
    checks.append(("route.json", (work / "route.json").is_file()))

    run([str(SKILL / "scripts/as_query_build.py"), "--plan", "work/plan.json", "--route", "work/route.json",
         "--subdomains", "work/subdomains", "--out", "work/commands.json",
         "--cli", "python3 scripts/anysearch_cli.py"], tmp)
    cmds = json.loads((work / "commands.json").read_text(encoding="utf-8"))
    checks.append(("commands.json 可解析且有 batch", bool(cmds["commands"])))

    run([str(SKILL / "scripts/as_parse.py"), "--raw", "work/raw", "--plan", "work/plan.json",
         "--out", "work/records.json"], tmp)
    recs = json.loads((work / "records.json").read_text(encoding="utf-8"))
    checks.append(("去重生效（utm 变体只留一条）", len(recs["records"]) == 3))
    checks.append(("官网分级为 official", any(r["tier"] == "official" for r in recs["records"])))

    run([str(SKILL / "scripts/as_evidence.py"), "--ledger", "work/evidence.json", "import",
         "--records", "work/records.json", "--only", "official,institution,media"], tmp)
    run([str(SKILL / "scripts/as_evidence.py"), "--ledger", "work/evidence.json", "claim",
         "--text", "AnySearch 覆盖 finance、academic、legal、health、code 等垂直域",
         "--sources", "S1", "--section", "能力范围"], tmp)
    run([str(SKILL / "scripts/as_evidence.py"), "--ledger", "work/evidence.json", "unconfirmed",
         "--text", "付费套餐限额", "--reason", "文档页未公开"], tmp)
    v = run([str(SKILL / "scripts/as_evidence.py"), "--ledger", "work/evidence.json", "verify"], tmp)
    checks.append(("verify 通过", v.returncode == 0))

    run([str(SKILL / "scripts/as_report.py"), "--evidence", "work/evidence.json",
         "--out", "out/report.md", "--title", "离线自检报告"], tmp)
    report = (tmp / "out/report.md").read_text(encoding="utf-8")
    checks.append(("报告含 [S1] 引用", "[S1]" in report))
    checks.append(("报告含未确认项段落", "未确认项" in report))

    v2 = run([str(SKILL / "scripts/as_evidence.py"), "--ledger", "work/evidence.json",
              "verify", "--report", "out/report.md"], tmp)
    checks.append(("报告引用可解析", v2.returncode == 0))

    print("\n=== 自检结果 ===")
    ok = True
    for name, passed in checks:
        print(("  ✓ " if passed else "  ✗ ") + name)
        ok = ok and passed
    print("结论：", "全部通过" if ok else "存在失败项")
    if args.keep:
        print("保留目录：", tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
