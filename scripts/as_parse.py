#!/usr/bin/env python3
"""解析 CLI 检索输出 → 结构化记录，做 URL 去重与来源分级。

用法：
    python3 scripts/as_parse.py --raw work/raw --plan work/plan.json [--out work/records.json]

raw 目录下放每个 batch 的原始输出（*.md 或 *.txt），文件名任意，按内容里的
"## Query N: …" 分块，用 plan.json 的 question 精确匹配回 intent id。
"""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlparse, urlunparse

SKILL_DIR = Path(__file__).resolve().parent.parent
TIERS = SKILL_DIR / "references" / "source-tiers.json"
QUERY_RE = re.compile(r"^##\s+Query\s+\d+[:：]\s*(.+)$")
RESULT_RE = re.compile(r"^##\s+Search Results\s*\((\d+)\s+results")
TITLE_RE = re.compile(r"^###\s+\d+\.\s*(.+)$")
URL_RE = re.compile(r"^-\s+\*\*URL\*\*:\s*(.+)$")


def classify(host, cfg):
    h = host.lower()
    for suffix in cfg["official_suffixes"]:
        if h.endswith(suffix):
            return "official"
    for d in cfg["official_domains"]:
        if h == d or h.endswith("." + d):
            return "official"
    for d in cfg["social_domains"]:
        if h == d or h.endswith("." + d):
            return "social"
    for suffix in cfg["institution_suffixes"]:
        if h.endswith(suffix):
            return "institution"
    for d in cfg["institution_domains"]:
        if h == d or h.endswith("." + d):
            return "institution"
    for d in cfg["media_domains"]:
        if h == d or h.endswith("." + d):
            return "media"
    return "unknown"


def norm_url(url):
    p = urlparse(url.strip())
    if not p.netloc:
        return None
    drop = [q for q in p.query.split("&") if q and not q.lower().startswith(("utm_", "spm", "from="))]
    return urlunparse((p.scheme or "https", p.netloc.lower().replace("www.", "", 1),
                       p.path.rstrip("/"), "", "&".join(drop), ""))


def parse_file(text):
    blocks, cur, rec = [], None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        m = QUERY_RE.match(line.strip())
        if m:
            cur = {"query": m.group(1).strip(), "records": [], "errors": [], "declared": None}
            blocks.append(cur)
            rec = None
            continue
        if cur is None:
            continue
        m = RESULT_RE.match(line.strip())
        if m:
            cur["declared"] = int(m.group(1))
            continue
        if line.strip().startswith("Search failed:") or line.strip().startswith("API Error:"):
            cur["errors"].append(line.strip())
            continue
        m = TITLE_RE.match(line.strip())
        if m:
            rec = {"title": m.group(1).strip(), "url": None, "summary": []}
            cur["records"].append(rec)
            continue
        m = URL_RE.match(line.strip())
        if m and rec is not None:
            rec["url"] = m.group(1).strip()
            continue
        if rec is not None and line.strip():
            rec["summary"].append(re.sub(r"^\s*-\s*", "", line.strip()))
    return blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", default="work/records.json")
    args = ap.parse_args()

    cfg = json.loads(TIERS.read_text(encoding="utf-8"))
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    qid_by_text = {i.get("question", "").strip(): i["id"] for i in plan["intents"]}

    records, errors, seen = [], [], {}
    raw_dir = Path(args.raw)
    files = sorted([p for p in raw_dir.rglob("*") if p.suffix in (".md", ".txt")])
    order = 0
    for f in files:
        for block in parse_file(f.read_text(encoding="utf-8", errors="replace")):
            qid = qid_by_text.get(block["query"], f"unmapped{order}")
            order += 1
            for err in block["errors"]:
                errors.append({"query_id": qid, "file": f.name, "message": err})
            for rec in block["records"]:
                if not rec["url"]:
                    continue
                key = norm_url(rec["url"])
                if key in seen:
                    seen[key]["duplicates"].append(rec["title"])
                    continue
                host = urlparse(rec["url"]).netloc.lower()
                item = {"id": f"R{len(records) + 1}", "query_id": qid, "query": block["query"],
                        "title": rec["title"], "url": rec["url"], "host": host,
                        "tier": classify(host, cfg), "summary": " ".join(rec["summary"])[:600],
                        "duplicates": []}
                seen[key] = item
                records.append(item)

    stats = {"files": len(files), "records": len(records), "errors": len(errors)}
    for t in ("official", "institution", "media", "social", "unknown"):
        stats[t] = sum(1 for r in records if r["tier"] == t)
    out = {"records": records, "errors": errors, "stats": stats}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"解析：{stats['files']} 个文件，{stats['records']} 条去重后记录，{stats['errors']} 个失败项")
    print("分级：official {official}｜institution {institution}｜media {media}｜social {social}｜unknown {unknown}".format(**stats))
    for r in records[:10]:
        print(f"  [{r['tier']}] {r['title'][:40]} — {r['host']}")
    for e in errors:
        print("  fail:", e["query_id"], e["message"][:80])
    print(f"→ {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
