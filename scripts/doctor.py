#!/usr/bin/env python3
"""生成后自检：文件齐全、后端能起、接口和首页都通。

python3 doctor.py <项目目录> [--port 8899]
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REQUIRED = [
    "server/app.py",
    "server/study.py",
    "web/index.html",
    "web/app.js",
    "web/style.css",
    "web/theme.css",
    "web/app-config.js",
    "web/vendor/marked.min.js",
    "web/vendor/katex.min.js",
    "start.py",
    "config.json",
]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url: str, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.status, resp.read()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args(argv)
    project = Path(args.project).expanduser().resolve()

    problems = []
    print(f"自检：{project}")
    print(f"Python: {sys.version.split()[0]}")
    if sys.version_info < (3, 9):
        problems.append("需要 Python 3.9+")

    for rel in REQUIRED:
        if not (project / rel).exists():
            problems.append(f"缺少文件 {rel}")
    if problems:
        for p in problems:
            print("  ✗", p)
        return 1
    print("  ✓ 文件齐全")

    bank = project / "data" / "bank" / "questions.json"
    qcount = 0
    if bank.exists():
        try:
            qcount = len(json.loads(bank.read_text(encoding="utf-8")).get("questions", []))
        except Exception as exc:
            problems.append(f"题库 JSON 损坏：{exc}")
    print(f"  ✓ 题库 {qcount} 题" + ("" if qcount else "（还没导题）"))

    index = project / "content" / "index.json"
    dcount = 0
    if index.exists():
        try:
            data = json.loads(index.read_text(encoding="utf-8"))
            dcount = sum(len(s.get("docs", [])) for s in data.get("sources", []))
        except Exception as exc:
            problems.append(f"笔记索引损坏：{exc}")
    print(f"  ✓ 笔记 {dcount} 篇" + ("" if dcount else "（还没整理笔记）"))

    port = args.port or free_port()
    proc = subprocess.Popen(
        [sys.executable, str(project / "server" / "app.py"), "--port", str(port), "--no-runtime-file"],
        cwd=str(project),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        ready = False
        for _ in range(60):
            try:
                status, _ = get(base + "/api/status", timeout=1)
                if status == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.3)
        if not ready:
            out = proc.stdout.read() if proc.stdout else ""
            problems.append("服务 20 秒内没起来\n" + out[-2000:])
        else:
            print(f"  ✓ 服务已启动 {base}")
            for path in ("/api/status", "/api/topics", "/api/catalog", "/api/dashboard", "/api/knowledge"):
                try:
                    status, body = get(base + path)
                    json.loads(body)
                    print(f"  ✓ {path} → {status}")
                except Exception as exc:
                    problems.append(f"{path} 异常：{exc}")
            try:
                status, body = get(base + "/")
                ok = status == 200 and b"app.js" in body
                print(f"  ✓ 首页 → {status}" + ("" if ok else "（内容异常）"))
                if not ok:
                    problems.append("首页内容异常")
            except Exception as exc:
                problems.append(f"首页异常：{exc}")
            if qcount:
                try:
                    status, body = get(base + "/api/questions/q0001")
                    json.loads(body)
                    print("  ✓ 单题接口正常")
                except Exception as exc:
                    problems.append(f"单题接口异常：{exc}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    if problems:
        print("\n发现问题：")
        for p in problems:
            print("  ✗", p)
        return 1
    print("\n自检通过。应用可以脱离任何 AI 客户端独立运行。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
