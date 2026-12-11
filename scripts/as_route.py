#!/usr/bin/env python3
"""把查询计划路由到 general / vertical / hybrid，并给出 domain 与 sub_domain 候选。

用法：
    python3 scripts/as_route.py --plan work/plan.json [--out work/route.json]

输入 plan.json：
{
  "topic": "…",
  "locale": "zh-CN",
  "intents": [
    {"id": "q1", "question": "…", "entity": "…",
     "domain": "finance", "sub_domain": "finance.quote", "params": {"type": "stock", "symbol": "AAPL"}}
  ]
}
只有 id 与 question 是必填；domain/sub_domain/params 可由模型显式指定，未指定则由关键词表推断。

输出 route.json：每个 intent 带 path、domain、sub_domain、命中的关键词，顶层给出需先发现的 domain 列表。
"""

import argparse
import json
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
KEYWORDS = SKILL_DIR / "references" / "domain-keywords.json"
LATIN = re.compile(r"[A-Za-z0-9\-]+")
CJK = re.compile(r"[一-鿿]")


def lower_text(text):
    return (text or "").lower()


def score_domains(text, table):
    """返回 [(domain, sub_domain, hit_count, hits, strong)]，按命中数与强词优先排序。"""
    t = lower_text(text)
    scored = []
    for domain, subs in table.items():
        if domain.startswith("_"):
            continue
        for sub, words in subs.items():
            hits, strong = [], False
            for w in words:
                is_strong = w.startswith("!")
                wl = (w[1:] if is_strong else w).lower()
                if CJK.search(wl):
                    found = wl in t
                else:
                    found = bool(re.search(r"(?<![a-z0-9])" + re.escape(wl) + r"(?![a-z0-9])", t))
                if found:
                    hits.append(wl)
                    strong = strong or is_strong
            if hits:
                scored.append((domain, sub, len(hits), hits, strong))
    scored.sort(key=lambda x: (not x[4], -x[2], x[0], x[1]))
    return scored


def route_intent(intent, table):
    text = " ".join([intent.get("question", ""), intent.get("entity", "")])
    scored = score_domains(text, table)
    explicit_domain = intent.get("domain")
    explicit_sub = intent.get("sub_domain")
    has_params = bool(intent.get("params"))

    if explicit_domain or has_params:
        domain = explicit_domain or (scored[0][0] if scored else None)
        sub = explicit_sub or (scored[0][1] if scored and scored[0][0] == domain else None)
        return {
            "id": intent["id"], "path": "vertical" if sub else "hybrid",
            "domain": domain, "sub_domain": sub, "reason": "模型显式指定 domain/params",
            "keyword_hits": [f"{s[0]}/{s[1]}:{','.join(s[3])}" for s in scored[:3]],
        }

    # 弱词只命中 1 个不足以判垂直，需 ≥2；强词（! 前缀）单独成立
    qualified = [s for s in scored if s[4] or s[2] >= 2]
    if not qualified:
        return {"id": intent["id"], "path": "general", "domain": None, "sub_domain": None,
                "reason": "无强触发词且弱词不足 2 个，走通用搜索",
                "keyword_hits": [f"{s[0]}/{s[1]}:{','.join(s[3])}" for s in scored[:3]]}

    top = qualified[0]
    competing = [s for s in qualified[1:] if s[2] == top[2]]
    path = "hybrid" if competing else "vertical"
    return {
        "id": intent["id"], "path": path, "domain": top[0], "sub_domain": top[1],
        "reason": ("命中多个同级候选，混合检索" if competing else f"命中 {top[0]}/{top[1]}"),
        "keyword_hits": [f"{s[0]}/{s[1]}:{','.join(s[3])}" for s in scored[:3]],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    table = json.loads(KEYWORDS.read_text(encoding="utf-8"))
    if not plan.get("intents"):
        raise SystemExit("plan.json 缺少 intents")

    routed = [route_intent(i, table) for i in plan["intents"]]
    domains = sorted({r["domain"] for r in routed if r.get("domain")})
    routes = {"topic": plan.get("topic", ""), "locale": plan.get("locale", "zh-CN"),
              "intents": routed, "domains_to_discover": domains}
    out = args.out or str(Path(args.plan).with_name("route.json"))
    Path(out).write_text(json.dumps(routes, ensure_ascii=False, indent=2), encoding="utf-8")

    for r in routed:
        print(f"{r['id']}: {r['path']}｜{r['domain'] or '—'}/{r['sub_domain'] or '—'}｜{r['reason']}")
    print(f"需先发现子域：{', '.join(domains) if domains else '无'}")
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
