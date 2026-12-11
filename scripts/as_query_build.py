#!/usr/bin/env python3
"""把 route.json 组装成可直接执行的 CLI 命令，并按子域 schema 校验必填参数。

用法：
    python3 scripts/as_query_build.py --plan work/plan.json --route work/route.json \
        --subdomains work/subdomains --out work/commands.json \
        [--cli "python3 /path/scripts/anysearch_cli.py"] [--max-results 5]

子域 schema 来自 S3 落盘的 get_sub_domains 输出（work/subdomains/<domain>.md）。
缺失的必填参数会被补成空字符串（后端要求全部出现），并记为 warning；
不认识的参数记 warning；必填参数在 schema 中根本不存在则记 error。
"""

import argparse
import json
import re
from pathlib import Path

PARAM_RE = re.compile(r"^-\s+`([a-zA-Z0-9_]+)`\s*(\(required\))?\s*:")
SUB_RE = re.compile(r"^###\s+([a-z_]+\.[a-z_]+)")


def parse_schema(md_text):
    """从 get_sub_domains 的 Markdown 输出解析 {sub_domain: {'required': [...], 'all': [...]}}。"""
    schema = {}
    current = None
    for line in md_text.splitlines():
        m = SUB_RE.match(line.strip())
        if m:
            current = m.group(1)
            schema[current] = {"required": [], "all": []}
            continue
        m = PARAM_RE.match(line.strip())
        if m and current:
            name, required = m.group(1), bool(m.group(2))
            schema[current]["all"].append(name)
            if required:
                schema[current]["required"].append(name)
    return schema


def load_schemas(dir_path):
    schema = {}
    d = Path(dir_path)
    if d.is_dir():
        for f in sorted(d.glob("*.md")):
            schema.update(parse_schema(f.read_text(encoding="utf-8")))
    return schema


def build_item(intent, route, schema, max_results, warnings, errors):
    iid = intent["id"]
    r = next((x for x in route["intents"] if x["id"] == iid), {})
    path = r.get("path", "general")
    item = {"query": intent.get("question", "").strip(), "max_results": int(intent.get("max_results", max_results))}
    if intent.get("zone"):
        item["zone"] = intent["zone"]
    if intent.get("language"):
        item["language"] = intent["language"]

    sub = r.get("sub_domain")
    if path in ("vertical", "hybrid") and sub:
        if sub not in schema:
            warnings.append(f"{iid}: 子域 {sub} 未在 get_sub_domains 缓存中，退回通用检索")
        else:
            params = dict(intent.get("params") or {})
            allowed = set(schema[sub]["all"])
            for k in list(params):
                if k not in allowed:
                    warnings.append(f"{iid}: 参数 {k} 不在 {sub} 的 schema 中，已丢弃以免后端校验失败")
                    params.pop(k)
            for k in schema[sub]["required"]:
                if k not in params:
                    params[k] = ""
                    warnings.append(f"{iid}: 必填参数 {k} 未提供，已补空字符串（可能返回空结果）")
            item["sub_domain"] = sub
            if params:
                item["sub_domain_params"] = ",".join(f"{k}={v}" for k, v in params.items())
            extra = intent.get("params")
            if not extra and schema[sub]["required"]:
                errors.append(f"{iid}: {sub} 有必填参数 {schema[sub]['required']}，plan 未提供值")
    elif path in ("vertical", "hybrid") and not sub:
        warnings.append(f"{iid}: 命中 {r.get('domain')} 但未确定子域，按通用检索执行")
    return item


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--route", required=True)
    ap.add_argument("--subdomains", default="work/subdomains")
    ap.add_argument("--cli", default=None)
    ap.add_argument("--max-results", type=int, default=5)
    ap.add_argument("--out", default="work/commands.json")
    args = ap.parse_args()

    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    route = json.loads(Path(args.route).read_text(encoding="utf-8"))
    schema = load_schemas(args.subdomains)

    cli = args.cli
    if not cli:
        conf = Path(__file__).resolve().parent.parent / "runtime.conf"
        if conf.is_file():
            for line in conf.read_text(encoding="utf-8").splitlines():
                if line.startswith("Command:"):
                    cli = line.split(":", 1)[1].strip()
    cli = cli or f"python3 {Path(__file__).resolve().parent / 'anysearch_cli.py'}"
    base = cli.split()

    warnings, errors = [], []
    items = []
    for intent in plan["intents"]:
        r = next((x for x in route["intents"] if x["id"] == intent["id"]), {})
        items.append(build_item(intent, route, schema, args.max_results, warnings, errors))
        if r.get("path") == "hybrid":
            # 混合：同一意图再跑一条通用查询，避免子域选窄导致漏检
            general = {k: v for k, v in intent.items() if k != "params"}
            general["id"] = intent["id"]
            general_item = build_item(general, {"intents": [{**r, "path": "general"}]}, schema, args.max_results, warnings, errors)
            items.append(general_item)

    commands = []
    domains = route.get("domains_to_discover") or []
    if domains:
        commands.append({"id": "subdomains", "kind": "get_sub_domains",
                         "argv": base + ["get_sub_domains", "--domains", ",".join(domains[:5])]})
    for start in range(0, len(items), 5):
        chunk = items[start:start + 5]
        commands.append({
            "id": f"batch{start // 5 + 1}", "kind": "batch_search",
            "argv": base + ["batch_search", "--queries", json.dumps(chunk, ensure_ascii=False)],
            "covers": [c["query"] for c in chunk],
        })

    out = {"commands": commands, "warnings": warnings, "errors": errors}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    for c in commands:
        print(f"[{c['id']}] {c['kind']}: {' '.join(c['argv'][1:])[:160]} …")
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("error:", e)
    print(f"→ {args.out}（{len(commands)} 条命令，{len(warnings)} 警告，{len(errors)} 错误）")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
