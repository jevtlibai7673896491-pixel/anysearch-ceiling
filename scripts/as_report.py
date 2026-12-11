#!/usr/bin/env python3
"""把证据账本渲染成「一句话判断 + 口径对质 + 反证三行 + 没查到」的 Markdown 报告。

用法：
    python3 scripts/as_report.py --evidence work/evidence.json --out out/report.md \
        [--title "报告标题"] [--scope "检索范围"] [--judgment "一句话判断"] \
        [--gauges work/gauges.json] [--counter work/counter.json] [--negatives work/negatives.json]

渲染规则：账本里没有的句子不会出现在报告里；来源清单只列被引用的来源。
"""

import argparse
import json
from datetime import datetime
from pathlib import Path


def _load(path):
    p = Path(path) if path else None
    if p and p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def _cite(ids):
    return "".join(f"[{x}]" for x in ids)


def _mark(c):
    """把原文锚点放在引用后面，读者可 30 秒回查。"""
    bits = []
    if c.get("anchor"):
        bits.append(f"锚点：{c['anchor']}")
    if c.get("quote"):
        bits.append(f"原文：“{c['quote']}”")
    return f"（{'｜'.join(bits)}）" if bits else ""


RESULT_CN = {
    "none": "没有找到能推翻它的材料",
    "conflict": "找到了相反口径",
    "support": "找到支持材料（仍需说明为什么保留）",
}
NEG_RESULT_CN = {"not_found": "未找到", "found": "找到了"}


def render(ledger, title, scope, judgment, gauges, counter, negatives):
    sections = {}
    for c in ledger["claims"]:
        sections.setdefault(c["section"] or "正文", []).append(c)

    cited = set()
    for c in ledger["claims"]:
        cited.update(c.get("source_ids") or [])

    lines = [f"# {title}", ""]
    lines.append(f"> 检索与核验时间：{datetime.now().astimezone().strftime('%Y-%m-%d %H:%M')}｜"
                 f"来源账本 {len(ledger['sources'])} 条｜被引用 {len(cited)} 条｜结论 {len(ledger['claims'])} 条")
    if scope:
        lines.append(f"> 检索范围：{scope}")
    if judgment:
        lines.append("")
        lines.append(f"> **一句话判断：{judgment}**")
    lines.append("")

    if gauges and gauges.get("metrics"):
        lines.append("## 口径对质")
        lines.append("")
        lines.append("| 指标 | 数值 | 口径（时间｜地域｜对象｜范围） | 来源 |")
        lines.append("| --- | --- | --- | --- |")
        for metric, block in gauges["metrics"].items():
            for g in block.get("gauges", []):
                val = f"{g.get('value')}{g.get('unit', '')}"
                definition = str(g.get("definition", "")).replace("|", "｜")
                src = g.get("source", "")
                cited.add(src)
                lines.append(f"| {metric} | {val} | {definition} | [{src}] |")
            if block.get("single_reason"):
                lines.append(f"| {metric} | — | 只找到一个口径 | — |")
        lines.append("")
        for metric, block in gauges["metrics"].items():
            if block.get("single_reason"):
                lines.append(f"- **{metric}**：只找到一个口径。{block['single_reason']}")
            elif block.get("reason"):
                lines.append(f"- **{metric}** 差值 {block.get('delta', '—')}：{block['reason']}")
        lines.append("")

    for name, claims in sections.items():
        lines.append(f"## {name}")
        lines.append("")
        for c in claims:
            flag = "（推断）" if c["confidence"] == "inferred" else ""
            cite = _cite(c.get("source_ids") or [])
            lines.append(f"- {c['text']}{flag} {cite}{_mark(c)}".rstrip())
        lines.append("")

    if counter and counter.get("entries"):
        lines.append("## 反证三行")
        lines.append("")
        for e in counter["entries"]:
            lines.append(f"### 对「{e.get('claim', '')}」")
            lines.append(f"- **反证**：`{e.get('query', '')}`")
            lines.append(f"- **结果**：{RESULT_CN.get(e.get('result'), e.get('result', ''))}。{e.get('note', '')}")
            lines.append(f"- **因此**：{e.get('therefore') or e.get('note', '')}")
            lines.append("")

    if negatives and negatives.get("entries"):
        lines.append("## 没查到")
        lines.append("")
        for n in negatives["entries"]:
            result = NEG_RESULT_CN.get(n.get("result"), n.get("result", ""))
            lines.append(f"- 搜了「{n.get('query', '')}」，预期「{n.get('expected', '')}」，"
                         f"结果：{result}。含义：{n.get('implication', '')}")
        lines.append("")

    if ledger.get("unconfirmed"):
        lines.append("## 未确认项")
        lines.append("")
        for u in ledger["unconfirmed"]:
            lines.append(f"- {u['text']}（原因：{u['reason']}）")
        lines.append("")

    lines.append("## 来源清单（只列被引用）")
    lines.append("")
    for s in ledger["sources"]:
        if s["id"] in cited:
            lines.append(f"- [{s['id']}] {s['title']} — {s['url']}（{s['tier']}，{s.get('method', 'search')}）")
    lines.append("")
    lines.append("_未被引用的来源已从清单删除：来源数量不是证据强度。_")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default="work/evidence.json")
    ap.add_argument("--out", default="out/report.md")
    ap.add_argument("--title", default=None)
    ap.add_argument("--scope", default="")
    ap.add_argument("--judgment", default="")
    ap.add_argument("--gauges", default="work/gauges.json")
    ap.add_argument("--counter", default="work/counter.json")
    ap.add_argument("--negatives", default="work/negatives.json")
    args = ap.parse_args()

    ledger = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
    if not ledger["claims"]:
        raise SystemExit("账本中没有结论，先执行 as_evidence.py claim")
    title = args.title or ledger.get("topic") or "检索报告"
    text = render(ledger, title, args.scope, args.judgment,
                  _load(args.gauges), _load(args.counter), _load(args.negatives))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"报告已生成：{args.out}（{len(text.splitlines())} 行，{len(ledger['claims'])} 条带来源结论）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
