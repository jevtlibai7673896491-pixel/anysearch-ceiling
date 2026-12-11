#!/usr/bin/env python3
"""证据账本：把检索记录转成可引用的来源，登记结论，校验「每条结论都有来源」。

用法：
    python3 scripts/as_evidence.py import --records work/records.json [--only official,institution]
    python3 scripts/as_evidence.py claim --text "……" --sources S1,S3 --section "办证条件" \
        [--confidence stated] [--quote "原文连续片段"] [--anchor "小节·第N句"] [--basis page]
    python3 scripts/as_evidence.py unconfirmed --text "……" --reason "官网截图未提供文字"
    python3 scripts/as_evidence.py verify [--report out/report.md] [--pages work/pages]
    python3 scripts/as_evidence.py list

账本默认写在 work/evidence.json，与任务工作目录绑定，不依赖会话上下文。
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

LEDGER = "work/evidence.json"
CITE_RE = re.compile(r"\[(S\d+)\]")


def load(path):
    p = Path(path)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"topic": "", "sources": [], "claims": [], "unconfirmed": [], "created": now()}


def now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def save(data, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def resolve_ref(ref, ledger):
    """S 编号或裸 URL 都解析成来源编号。"""
    if re.fullmatch(r"S\d+", ref):
        return ref if any(s["id"] == ref for s in ledger["sources"]) else None
    for s in ledger["sources"]:
        if s["url"].rstrip("/") == ref.rstrip("/"):
            return s["id"]
    return None


TIER_RANK = {"official": 0, "institution": 1, "media": 2, "unknown": 3, "social": 4}


def cmd_import(args, ledger):
    recs = json.loads(Path(args.records).read_text(encoding="utf-8"))["records"]
    recs.sort(key=lambda r: TIER_RANK.get(r.get("tier"), 9))
    only = set(args.only.split(",")) if args.only else None
    added = 0
    existing = {s["url"].rstrip("/") for s in ledger["sources"]}
    for r in recs:
        if only and r["tier"] not in only:
            continue
        if r["url"].rstrip("/") in existing:
            continue
        sid = f"S{len(ledger['sources']) + 1}"
        ledger["sources"].append({
            "id": sid, "url": r["url"], "title": r["title"], "tier": r["tier"],
            "query_id": r.get("query_id"), "retrieved_at": now(),
            "method": args.method, "summary": r.get("summary", "")[:300],
        })
        existing.add(r["url"].rstrip("/"))
        added += 1
    print(f"新增来源 {added} 条，账本共 {len(ledger['sources'])} 条")


def cmd_add(args, ledger):
    url = args.url.strip()
    if any(s["url"].rstrip("/") == url.rstrip("/") for s in ledger["sources"]):
        print("来源已存在，跳过")
        return
    tier = args.tier or classify_domain(url)
    sid = f"S{len(ledger['sources']) + 1}"
    ledger["sources"].append({
        "id": sid, "url": url, "title": args.title or url.split("//")[-1].split("/")[0],
        "tier": tier, "query_id": None, "retrieved_at": now(),
        "method": args.method, "summary": (args.summary or "")[:300],
    })
    print(f"登记来源 {sid} [{tier}] {ledger['sources'][-1]['title']}")


def classify_domain(url):
    cfg_path = Path(__file__).resolve().parent.parent / "references" / "source-tiers.json"
    if not cfg_path.is_file():
        return "unknown"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    from urllib.parse import urlparse
    host = urlparse(url).netloc.lower()
    for suf in cfg["official_suffixes"]:
        if host.endswith(suf):
            return "official"
    for d in cfg["official_domains"]:
        if host == d or host.endswith("." + d):
            return "official"
    for d in cfg["social_domains"]:
        if host == d or host.endswith("." + d):
            return "social"
    for suf in cfg["institution_suffixes"]:
        if host.endswith(suf):
            return "institution"
    for d in cfg["institution_domains"]:
        if host == d or host.endswith("." + d):
            return "institution"
    for d in cfg["media_domains"]:
        if host == d or host.endswith("." + d):
            return "media"
    return "unknown"


def cmd_claim(args, ledger):
    ids = []
    for ref in (args.sources or "").split(","):
        if not ref.strip():
            continue
        sid = resolve_ref(ref.strip(), ledger)
        if not sid:
            raise SystemExit(f"来源无法解析：{ref}（先 import 或改用裸 URL）")
        ids.append(sid)
    cid = f"C{len(ledger['claims']) + 1}"
    ledger["claims"].append({"id": cid, "text": args.text, "section": args.section or "正文",
                             "source_ids": ids, "confidence": args.confidence,
                             "quote": (args.quote or "").strip(),
                             "anchor": (args.anchor or "").strip(),
                             "basis": args.basis,
                             "added_at": now()})
    print(f"登记结论 {cid}（{args.confidence}，来源 {'/'.join(ids) or '无'}）")


def cmd_unconfirmed(args, ledger):
    ledger["unconfirmed"].append({"text": args.text, "reason": args.reason})
    print(f"登记未确认项 {len(ledger['unconfirmed'])} 条")


def _norm(s):
    """比较原文时只保留文字，忽略空白与标点差异。"""
    return re.sub(r"[\s\u3000，。、；：（）()“”\"'‘’·…—\-]+", "", s or "")


def _page_text(pages_dir):
    texts = []
    p = Path(pages_dir)
    if p.is_dir():
        for f in sorted(p.glob("*.md")):
            texts.append(_norm(f.read_text(encoding="utf-8", errors="replace")))
    return texts


def cmd_verify(args, ledger):
    problems, warns = [], []
    ids = {s["id"] for s in ledger["sources"]}
    pages = _page_text(args.pages)
    for s in ledger["sources"]:
        if not s["url"].startswith(("http://", "https://")):
            problems.append(f"{s['id']} URL 非法：{s['url']}")
    for c in ledger["claims"]:
        missing = [x for x in c["source_ids"] if x not in ids]
        if missing:
            problems.append(f"{c['id']} 引用了不存在的来源 {missing}")
        if c["confidence"] == "stated" and not c["source_ids"]:
            problems.append(f"{c['id']} 为事实性结论但无来源")
        tiers = {next(s["tier"] for s in ledger["sources"] if s["id"] == x) for x in c["source_ids"] if x in ids}
        if c["confidence"] == "stated" and tiers and not (tiers & {"official", "institution"}):
            warns.append(f"{c['id']} 仅有媒体/UGC 来源（{sorted(tiers)}），建议补一手来源或降级为 inferred")
        # 原文锚点：有 quote 就必须能在已存页面的正文里逐字找到（忽略空白/标点）
        quote = c.get("quote") or ""
        if quote:
            if len(quote) > 60:
                warns.append(f"{c['id']} quote 超过 60 字，锚点会失效")
            if pages and _norm(quote) not in "".join(pages):
                problems.append(f"{c['id']} quote 在 work/pages 中找不到：{quote[:30]}…")
            if not c.get("anchor"):
                warns.append(f"{c['id']} 有 quote 但缺 anchor")
        elif c["confidence"] == "stated":
            warns.append(f"{c['id']} 没有原文 quote，只算摘要级证据")
        if c["confidence"] == "stated" and c.get("basis") != "page":
            warns.append(f"{c['id']} basis={c.get('basis') or 'snippet'}，不能进入一句话判断")
    for u in ledger["unconfirmed"]:
        if not u.get("reason"):
            problems.append(f"未确认项缺原因：{u['text'][:30]}")

    if args.report:
        text = Path(args.report).read_text(encoding="utf-8")
        cited = set(CITE_RE.findall(text))
        unknown = sorted(cited - ids)
        if unknown:
            problems.append(f"报告引用了账本中不存在的来源：{unknown}")
        bare = [c["id"] for c in ledger["claims"]
                if c["confidence"] == "stated" and c["text"][:20] not in text]
        if bare:
            warns.append(f"这些结论未写入报告：{bare[:5]}")

    print(f"来源 {len(ledger['sources'])} 条｜结论 {len(ledger['claims'])} 条｜未确认 {len(ledger['unconfirmed'])} 条")
    for w in warns:
        print("warning:", w)
    for p in problems:
        print("error:", p)
    print("校验" + ("通过" if not problems else f"失败（{len(problems)} 项）"))
    return 0 if not problems else 1


def cmd_list(args, ledger):
    for s in ledger["sources"]:
        print(f"{s['id']} [{s['tier']}] {s['title'][:40]} — {s['url']}")
    for c in ledger["claims"]:
        mark = "锚" if c.get("quote") and c.get("anchor") else "摘"
        print(f"{c['id']} ({c['confidence']}/{mark}) {'/'.join(c['source_ids']) or '无来源'} {c['text'][:40]}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=LEDGER)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import")
    p.add_argument("--records", required=True)
    p.add_argument("--only", default="")
    p.add_argument("--method", default="search")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("add")
    p.add_argument("--url", required=True)
    p.add_argument("--title", default=None)
    p.add_argument("--tier", default=None, choices=["official", "institution", "media", "social", "unknown"])
    p.add_argument("--method", default="extract")
    p.add_argument("--summary", default="")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("claim")
    p.add_argument("--text", required=True)
    p.add_argument("--sources", default="")
    p.add_argument("--section", default="正文")
    p.add_argument("--confidence", default="stated", choices=["stated", "inferred"])
    p.add_argument("--quote", default="", help="逐字摘自页面的连续片段，≤40 字最佳")
    p.add_argument("--anchor", default="", help="如「筹资标准·第2句」，用于回查")
    p.add_argument("--basis", default="snippet", choices=["page", "snippet", "model"])
    p.set_defaults(func=cmd_claim)

    p = sub.add_parser("unconfirmed")
    p.add_argument("--text", required=True)
    p.add_argument("--reason", required=True)
    p.set_defaults(func=cmd_unconfirmed)

    p = sub.add_parser("verify")
    p.add_argument("--report", default=None)
    p.add_argument("--pages", default="work/pages")
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("list")
    p.set_defaults(func=cmd_list)

    args = ap.parse_args()
    ledger = load(args.ledger)
    rc = args.func(args, ledger)
    save(ledger, args.ledger)
    return rc or 0


if __name__ == "__main__":
    raise SystemExit(main())
