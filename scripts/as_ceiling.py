#!/usr/bin/env python3
"""天花板账本：口径对质（gauge）、反证（counter）、空白（negative）与交付校验。

用法：
    python3 scripts/as_ceiling.py gauge add --metric "个人缴费" --value 450 --unit 元 \
        --definition "2027|福州|个人|基本医保" --source S1 [--quote "..."] [--anchor "..."]
    python3 scripts/as_ceiling.py gauge explain --metric "个人缴费" --delta 50 --reason "……"
    python3 scripts/as_ceiling.py gauge single --metric "缴费截止日" --reason "……"
    python3 scripts/as_ceiling.py counter add --key main --claim "……" --query "……" \
        --result none|support|conflict --note "……" [--therefore "……"]
    python3 scripts/as_ceiling.py negative add --query "……" --expected "……" \
        --result not_found --implication "……"
    python3 scripts/as_ceiling.py check --report out/report.md --evidence work/evidence.json
    python3 scripts/as_ceiling.py score --evidence work/evidence.json

返回码：0 通过，1 不通过，2 文件/格式错误。
"""

import argparse
import json
import re
import sys
from pathlib import Path

GAUGES = "work/gauges.json"
COUNTER = "work/counter.json"
NEGATIVES = "work/negatives.json"
EVIDENCE = "work/evidence.json"
OBVIOUS = "work/obvious.md"

GENERIC = ["据多家媒体报道", "综合多方信息", "业内人士称", "建议持续关注",
           "建议关注", "仅供参考", "约", "左右", "大致"]


def load(path, default):
    p = Path(path)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return default


def save(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def cmd_gauge_add(args):
    data = load(args.file, {"metrics": {}})
    block = data["metrics"].setdefault(args.metric, {"gauges": []})
    parts = [x.strip() for x in args.definition.split("|")]
    if len(parts) != 4 or any(not x for x in parts):
        raise SystemExit("definition 必须是四段：时间|地域|对象|范围，例如 2027|福州|个人|基本医保")
    block["gauges"].append({
        "value": args.value, "unit": args.unit, "definition": args.definition,
        "source": args.source, "quote": args.quote or "", "anchor": args.anchor or "",
    })
    save(args.file, data)
    print(f"登记口径：{args.metric}={args.value}{args.unit}（{args.definition}｜{args.source}）")


def cmd_gauge_explain(args):
    data = load(args.file, {"metrics": {}})
    if args.metric not in data["metrics"]:
        raise SystemExit(f"没有指标「{args.metric}」，先 gauge add")
    block = data["metrics"][args.metric]
    block["delta"] = args.delta
    block["reason"] = args.reason
    save(args.file, data)
    print(f"登记差值：{args.metric} Δ={args.delta}｜{args.reason}")


def cmd_gauge_single(args):
    data = load(args.file, {"metrics": {}})
    block = data["metrics"].setdefault(args.metric, {"gauges": []})
    block["single_reason"] = args.reason
    save(args.file, data)
    print(f"声明单口径：{args.metric}｜{args.reason}")


def cmd_counter_add(args):
    data = load(args.file, {"entries": []})
    data["entries"].append({
        "claim": args.claim, "query": args.query, "result": args.result,
        "note": args.note, "therefore": args.therefore or args.note, "key": args.key,
    })
    save(args.file, data)
    print(f"登记反证：{args.query} → {args.result}")


def cmd_negative_add(args):
    data = load(args.file, {"entries": []})
    data["entries"].append({
        "query": args.query, "expected": args.expected,
        "result": args.result, "implication": args.implication,
    })
    save(args.file, data)
    print(f"登记空白：{args.query} → {args.result}")


def _check_gauges(gauges, errors, warns):
    if not gauges or not gauges.get("metrics"):
        errors.append("没有口径对质：至少登记 1 个指标")
        return
    for metric, block in gauges["metrics"].items():
        gs = block.get("gauges", [])
        for g in gs:
            parts = [x.strip() for x in str(g.get("definition", "")).split("|")]
            if len(parts) != 4 or any(not x for x in parts):
                errors.append(f"指标「{metric}」的口径不是四段：{g.get('definition')}")
            if not g.get("source"):
                errors.append(f"指标「{metric}」有一条口径缺 source")
        if len(gs) < 2 and not block.get("single_reason"):
            errors.append(f"指标「{metric}」只有 {len(gs)} 个口径，且没有 single 声明")
        nums = [_num(g.get("value")) for g in gs]
        if len(nums) >= 2 and all(n is not None for n in nums):
            if max(nums) != min(nums) and not block.get("reason"):
                errors.append(f"指标「{metric}」数值不同但没有 explain 差值原因")
        if len(gs) < 2 and block.get("reason"):
            warns.append(f"指标「{metric}」是单口径却写了差值，检查是否自相矛盾")


def _check_counter(counter, errors):
    entries = (counter or {}).get("entries", [])
    if not any(e.get("key") for e in entries):
        errors.append("没有 --key main 的反证：签名缺失")
    for e in entries:
        if not e.get("query") or not e.get("note"):
            errors.append("反证条目缺 query 或 note")
        if e.get("result") not in {"none", "support", "conflict"}:
            errors.append(f"反证结果非法：{e.get('result')}")


def _check_negatives(negatives, errors):
    entries = (negatives or {}).get("entries", [])
    if len(entries) < 3:
        errors.append(f"空白账本只有 {len(entries)} 条，至少 3 条（未公布政策/找不到原文/被排除口径）")
    for e in entries:
        if not e.get("implication"):
            errors.append(f"空白条目缺含义：{e.get('query')}")


def _check_evidence(evidence, errors, warns):
    claims = (evidence or {}).get("claims", [])
    if not claims:
        errors.append("证据账本没有结论")
        return
    stated = [c for c in claims if c.get("confidence") == "stated"]
    anchored = [c for c in stated if c.get("quote") and c.get("anchor") and c.get("basis") == "page"]
    ratio = len(anchored) / len(stated) if stated else 1.0
    if ratio < 0.7:
        errors.append(f"只有 {ratio:.0%} 的 stated 结论带 quote+anchor+page，低于 70%")
    elif ratio < 1.0:
        warns.append(f"{len(stated) - len(anchored)} 条 stated 结论仍只有摘要级证据")


def cmd_check(args):
    errors, warns = [], []
    obvious = Path(args.obvious)
    if not obvious.is_file() or len(obvious.read_text(encoding="utf-8").strip()) < 10:
        errors.append("work/obvious.md 缺失：没有封存显然版本，就会给它抛光")

    gauges = load(args.gauges, None)
    counter = load(args.counter, None)
    negatives = load(args.negatives, None)
    evidence = load(args.evidence, None)
    _check_gauges(gauges, errors, warns)
    _check_counter(counter, errors)
    _check_negatives(negatives, errors)
    _check_evidence(evidence, errors, warns)

    if args.report:
        p = Path(args.report)
        if not p.is_file():
            errors.append(f"报告不存在：{args.report}")
        else:
            text = p.read_text(encoding="utf-8")
            for need in ("一句话判断", "口径对质", "反证三行", "没查到"):
                if need not in text:
                    errors.append(f"报告缺「{need}」段")
            hits = [w for w in GENERIC if w in text]
            if hits:
                warns.append(f"报告含均值词：{hits}（逐条确认是否删掉）")

    print(f"口径 {len((gauges or {}).get('metrics', {}))} 个｜反证 {len((counter or {}).get('entries', []))} 条｜"
          f"空白 {len((negatives or {}).get('entries', []))} 条｜结论 {len((evidence or {}).get('claims', []))} 条")
    for w in warns:
        print("warning:", w)
    for e in errors:
        print("error:", e)
    print("天花板校验" + ("通过" if not errors else f"失败（{len(errors)} 项）"))
    return 0 if not errors else 1


def cmd_score(args):
    evidence = load(args.evidence, {})
    gauges = load(args.gauges, {})
    counter = load(args.counter, {})
    negatives = load(args.negatives, {})
    claims = evidence.get("claims", [])
    sources = {s["id"]: s for s in evidence.get("sources", [])}
    cited = set()
    for c in claims:
        cited.update(c.get("source_ids") or [])
    first = [s for sid, s in sources.items() if sid in cited and s.get("tier") in ("official", "institution")]
    print("五维证据计数（用于人工打分，不是自动分数）")
    print(f"一手源密度：被引用的一手源 {len(first)}/{len(cited)}（{len(first) / max(len(cited), 1):.0%}）")
    metrics = gauges.get("metrics", {})
    multi = [m for m, b in metrics.items() if len(b.get("gauges", [])) >= 2]
    keys = [e for e in counter.get("entries", []) if e.get("key")]
    print(f"矛盾暴露：多口径指标 {len(multi)} 个｜key 反证 {len(keys)} 条")
    four = [g for b in metrics.values() for g in b.get("gauges", [])
            if len(str(g.get("definition", "")).split("|")) == 4]
    total = sum(len(b.get("gauges", [])) for b in metrics.values())
    print(f"口径清晰：四段定义 {len(four)}/{total}")
    print(f"覆盖边界：空白 {len(negatives.get('entries', []))} 条")
    stated = [c for c in claims if c.get("confidence") == "stated"]
    anchored = [c for c in stated if c.get("quote") and c.get("anchor") and c.get("basis") == "page"]
    print(f"可复核性：原文锚点 {len(anchored)}/{len(stated)}（{len(anchored) / max(len(stated), 1):.0%}）")
    return 0


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("gauge").add_subparsers(dest="gcmd", required=True)
    p = g.add_parser("add")
    for name in ("--metric", "--value", "--unit", "--definition", "--source"):
        p.add_argument(name, required=True)
    p.add_argument("--quote", default="")
    p.add_argument("--anchor", default="")
    p.add_argument("--file", default=GAUGES)
    p.set_defaults(func=cmd_gauge_add)

    p = g.add_parser("explain")
    p.add_argument("--metric", required=True)
    p.add_argument("--delta", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--file", default=GAUGES)
    p.set_defaults(func=cmd_gauge_explain)

    p = g.add_parser("single")
    p.add_argument("--metric", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--file", default=GAUGES)
    p.set_defaults(func=cmd_gauge_single)

    c = sub.add_parser("counter").add_subparsers(dest="ccmd", required=True)
    p = c.add_parser("add")
    p.add_argument("--claim", required=True)
    p.add_argument("--query", required=True)
    p.add_argument("--result", required=True, choices=["none", "support", "conflict"])
    p.add_argument("--note", required=True)
    p.add_argument("--therefore", default="")
    p.add_argument("--key", action="store_true", help="标记为主要判断的反证（签名必需）")
    p.add_argument("--file", default=COUNTER)
    p.set_defaults(func=cmd_counter_add)

    n = sub.add_parser("negative").add_subparsers(dest="ncmd", required=True)
    p = n.add_parser("add")
    p.add_argument("--query", required=True)
    p.add_argument("--expected", required=True)
    p.add_argument("--result", default="not_found")
    p.add_argument("--implication", required=True)
    p.add_argument("--file", default=NEGATIVES)
    p.set_defaults(func=cmd_negative_add)

    p = sub.add_parser("check")
    p.add_argument("--report", default="out/report.md")
    p.add_argument("--evidence", default=EVIDENCE)
    p.add_argument("--gauges", default=GAUGES)
    p.add_argument("--counter", default=COUNTER)
    p.add_argument("--negatives", default=NEGATIVES)
    p.add_argument("--obvious", default=OBVIOUS)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("score")
    p.add_argument("--evidence", default=EVIDENCE)
    p.add_argument("--gauges", default=GAUGES)
    p.add_argument("--counter", default=COUNTER)
    p.add_argument("--negatives", default=NEGATIVES)
    p.set_defaults(func=cmd_score)

    args = ap.parse_args(argv[1:])
    return args.func(args) or 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
