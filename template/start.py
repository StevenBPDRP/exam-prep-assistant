#!/usr/bin/env python3
"""跨平台启动引擎：已运行就直接打开页面；没运行就后台拉起服务再打开页面。

由 macOS 的 .app / .command、Windows 的 start.bat、Linux 的 start.sh 调用。
只依赖 Python 标准库，不需要任何 AI 客户端、运行时或第三方包。
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RUNTIME = DATA / "runtime.json"
LOG = DATA / "server.out.log"


def log(msg: str) -> None:
    print(f"[{app_name()}] {msg}", flush=True)


def fetch_status(port: int, timeout: float = 1.2):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def my_app_id() -> str:
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        return str(cfg.get("app_id") or "")
    except Exception:
        return ""


def http_ok(port: int, timeout: float = 1.2) -> bool:
    """只有对端确实是本应用（app_id 一致）才算就绪，避免抢占别人的 8770。"""
    status = fetch_status(port, timeout)
    if not status:
        return False
    mine = my_app_id()
    if not mine:
        return True
    return status.get("app_id") == mine


def read_runtime():
    try:
        info = json.loads(RUNTIME.read_text(encoding="utf-8"))
        port = int(info.get("port"))
        return port if 0 < port < 65536 else None
    except Exception:
        return None


def configured_port() -> int:
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        return int(cfg.get("port") or 8770)
    except Exception:
        return 8770


def app_name() -> str:
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        return str(cfg.get("app_name") or "备考小助手")
    except Exception:
        return "备考小助手"


def configured_host() -> str:
    """默认只监听本机；手机版式配合 --lan 生成时才是 0.0.0.0。"""
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        return str(cfg.get("host") or "127.0.0.1")
    except Exception:
        return "127.0.0.1"


def local_ip() -> str:
    """取本机在局域网中的地址，仅用于打印提示，不参与服务绑定。"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return ""


def spawn_server(port: int, host: str = "127.0.0.1") -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(ROOT / "server" / "app.py"), "--port", str(port), "--host", host]
    kwargs = {
        "cwd": str(ROOT),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        flags = 0
        flags |= getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
        flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        kwargs["creationflags"] = flags
    else:
        kwargs["start_new_session"] = True
    with LOG.open("a", encoding="utf-8") as log_fh:
        kwargs["stdout"] = log_fh
        kwargs["stderr"] = subprocess.STDOUT
        subprocess.Popen(cmd, **kwargs)


def wait_ready(deadline: float = 25.0) -> int | None:
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        port = read_runtime() or configured_port()
        if http_ok(port):
            return port
        # 服务自己挑了别的端口时，runtime.json 会写出来，轮询即可
        time.sleep(0.4)
    # 最后再扫一遍常见端口段，防止 runtime.json 写失败
    base = configured_port()
    for offset in range(0, 6):
        if http_ok(base + offset):
            return base + offset
    return None


def main() -> int:
    if sys.version_info < (3, 9):
        print("Python 3.9 or newer is required.")
        return 1
    name = app_name()
    port = read_runtime()
    if port and http_ok(port):
        url = f"http://127.0.0.1:{port}/"
        log(f"{name} 已在运行，直接打开 {url}")
        webbrowser.open(url)
        return 0

    base = configured_port()
    if http_ok(base):
        webbrowser.open(f"http://127.0.0.1:{base}/")
        return 0

    host = configured_host()
    log(f"正在启动 {name} 本地服务…")
    try:
        spawn_server(base, host)
    except Exception as exc:
        log(f"启动失败：{exc}")
        return 1

    port = wait_ready()
    if not port:
        log("服务在 25 秒内没有响应。")
        log(f"请查看日志：{LOG}")
        return 1

    url = f"http://127.0.0.1:{port}/"
    log(f"已就绪：{url}")
    if host == "0.0.0.0":
        ip = local_ip()
        if ip:
            log(f"手机版访问地址（同一 Wi-Fi）：http://{ip}:{port}/")
        else:
            log("已允许局域网访问，但没取到本机局域网 IP；可在系统网络设置里查看。")
    webbrowser.open(url)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
