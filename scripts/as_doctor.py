#!/usr/bin/env python3
"""AnySearch 运行时自检：探测可用 CLI、校验脚本完整性、写 runtime.conf、可选连通性探测。

用法：
    python3 scripts/as_doctor.py [--probe] [--json]

产物：
    <skill_dir>/runtime.conf   # Runtime / Command 两行，供后续步骤直接读取
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CLI = {
    "python": SKILL_DIR / "scripts" / "anysearch_cli.py",
    "node": SKILL_DIR / "scripts" / "anysearch_cli.js",
    "bash": SKILL_DIR / "scripts" / "anysearch_cli.sh",
    "powershell": SKILL_DIR / "scripts" / "anysearch_cli.ps1",
}


def run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return 1, str(exc)


def detect():
    """按 Python > Node > Shell 的顺序探测。"""
    for exe in ("python3", "python"):
        if shutil.which(exe):
            rc, out = run([exe, "-c", "import sys,requests;print(sys.version.split()[0])"])
            if rc == 0:
                return {"runtime": "python", "command": f"{exe} {CLI['python']}", "detail": out.strip()}
    if shutil.which("node"):
        rc, out = run(["node", "--version"])
        if rc == 0:
            return {"runtime": "node", "command": f"node {CLI['node']}", "detail": out.strip()}
    if os.name == "nt" and shutil.which("powershell"):
        return {"runtime": "powershell", "command": f"powershell -ExecutionPolicy Bypass -File {CLI['powershell']}", "detail": "powershell"}
    if shutil.which("bash") and shutil.which("curl") and shutil.which("jq"):
        return {"runtime": "bash", "command": f"bash {CLI['bash']}", "detail": "bash+jq+curl"}
    return None


def verify_checksums():
    sums = SKILL_DIR / "SHA256SUMS.txt"
    if not sums.is_file():
        return {"checked": False, "reason": "SHA256SUMS.txt 缺失"}
    bad = []
    ok = 0
    for line in sums.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        digest, _, rel = line.partition("  ")
        target = SKILL_DIR / rel.strip()
        if not target.is_file():
            bad.append(f"缺失 {rel}")
            continue
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != digest:
            bad.append(f"哈希不符 {rel}")
        else:
            ok += 1
    return {"checked": True, "ok": ok, "bad": bad}


def load_env_key():
    env = SKILL_DIR / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ANYSEARCH_API_KEY="):
                return "env_file"
    return "process_env" if os.environ.get("ANYSEARCH_API_KEY") else "anonymous"


def write_conf(command):
    conf = SKILL_DIR / "runtime.conf"
    conf.write_text(f"Runtime: {command.split()[0]}\nCommand: {command}\n", encoding="utf-8")
    return str(conf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true", help="匿名/密钥模式下各跑一次真实搜索")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    result = {"checked_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")}
    rt = detect()
    result["runtime"] = rt
    result["checksums"] = verify_checksums()
    result["key_mode"] = load_env_key()

    if rt:
        result["runtime_conf"] = write_conf(rt["command"])
        rc, out = run(rt["command"].split() + ["doc"])
        result["doc_selftest"] = {"ok": rc == 0, "head": out.strip().splitlines()[:1]}
        if args.probe:
            rc, out = run(rt["command"].split() + ["search", "anysearch skill", "--max_results", "1"])
            result["probe"] = {"ok": rc == 0 and "Search Results" in out, "exit": rc,
                               "head": "\n".join(out.strip().splitlines()[:3])}
    else:
        result["error"] = "未找到可用运行时（需 Python3.6+ 含 requests，或 Node12+，或 bash+jq+curl）"

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"运行时：{rt['runtime'] if rt else '无'}｜命令：{rt['command'] if rt else '—'}")
        print(f"哈希校验：{result['checksums']}")
        print(f"密钥模式：{result['key_mode']}")
        if "doc_selftest" in result:
            print(f"doc 自检：{result['doc_selftest']}")
        if "probe" in result:
            print(f"连通探测：{result['probe']}")
        if "error" in result:
            print("错误：" + result["error"])
    return 0 if rt and not result["checksums"].get("bad") else 1


if __name__ == "__main__":
    sys.exit(main())
