#!/usr/bin/env python3
"""把备考项目打包成单个 macOS .app：原生 WKWebView 窗口，不挂浏览器。

构建期需要：macOS + swiftc + PyInstaller（python3 -m pip install pyinstaller）。
成品运行时不需要 Python、不需要浏览器、不需要本脚本——全部打进 .app。

用法：
  python3 package_app.py <项目目录> [--out <输出.app>] [--name <应用名>]
                         [--no-sign] [--keep-build] [--no-desktop]

产物结构：
  <name>.app/
    Contents/
      Info.plist
      MacOS/host                     <- Swift 原生壳（NSWindow + WKWebView）
      Resources/
        applet.icns
        payload/                     <- web / data / content / config.json
        runtime/                     <- PyInstaller 打出的 Python 后端
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from common import validate_app_name

# ------------------------------------------------------------------ 原生壳
# 直接内嵌，保证 package_app.py 复制到项目 tools/ 后仍是单文件可运行。
SWIFT_MAIN = r'''import Cocoa
import WebKit
import Foundation

private let homeKey = "EXAMPREP_HOME"

@objc final class HostDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var webView: WKWebView?
    var serverProcess: Process?
    var pollTimer: Timer?
    var deadline = Date().addingTimeInterval(30)
    var appName = "备考小助手"
    var appId = ""
    var dataHome: URL!
    var resourceRoot: URL!

    func applicationDidFinishLaunching(_ notification: Notification) {
        resourceRoot = URL(fileURLWithPath: Bundle.main.resourcePath ?? "")
        let payload = resourceRoot.appendingPathComponent("payload")

        // 身份与端口从包内 config.json 读取，避免编译期注入中文转义问题
        if let raw = try? Data(contentsOf: payload.appendingPathComponent("config.json")),
           let cfg = (try? JSONSerialization.jsonObject(with: raw)) as? [String: Any] {
            appName = cfg["app_name"] as? String ?? appName
            appId = cfg["app_id"] as? String ?? appId
        }

        // 数据落在 ~/Library/Application Support/<app_id>，不写进签名 bundle
        let fm = FileManager.default
        let support = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? fm.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support")
        dataHome = support.appendingPathComponent(appId.isEmpty ? "examprep-local" : appId,
                                                  isDirectory: true)
        if !fm.fileExists(atPath: dataHome.path) {
            try? fm.createDirectory(at: dataHome, withIntermediateDirectories: true)
            try? fm.copyItem(at: payload, to: dataHome)
        }

        // 启动内置 Python 后端（PyInstaller onedir 产物）
        let exe = resourceRoot.appendingPathComponent("runtime/examserver")
        guard fm.isExecutableFile(atPath: exe.path) else {
            fail("内置服务缺失：\(exe.path)")
            return
        }
        let proc = Process()
        proc.executableURL = exe
        proc.arguments = ["--host", "127.0.0.1"]
        var env = ProcessInfo.processInfo.environment
        env[homeKey] = dataHome.path
        proc.environment = env

        let logDir = dataHome.appendingPathComponent("data", isDirectory: true)
        try? fm.createDirectory(at: logDir, withIntermediateDirectories: true)
        let logURL = logDir.appendingPathComponent("server.out.log")
        fm.createFile(atPath: logURL.path, contents: nil)
        if let fh = FileHandle(forWritingAtPath: logURL.path) {
            fh.seekToEndOfFile()
            proc.standardOutput = fh
            proc.standardError = fh
        }
        do {
            try proc.run()
            serverProcess = proc
        } catch {
            fail("服务启动失败：\(error.localizedDescription)")
            return
        }

        pollTimer = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) {
            [weak self] _ in self?.poll()
        }
    }

    private func poll() {
        if Date() > deadline {
            pollTimer?.invalidate()
            fail("服务在 30 秒内未就绪，请查看日志：\(dataHome.appendingPathComponent("data/server.out.log").path)")
            return
        }
        let rtURL = dataHome.appendingPathComponent("data/runtime.json")
        guard let rtRaw = try? Data(contentsOf: rtURL),
              let rt = (try? JSONSerialization.jsonObject(with: rtRaw)) as? [String: Any],
              let p = rt["port"] as? Int else { return }
        let statusURL = URL(string: "http://127.0.0.1:\(p)/api/status")!
        let expected = self.appId
        URLSession.shared.dataTask(with: statusURL) { [weak self] data, _, _ in
            guard let data = data,
                  let obj = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
                  let got = obj["app_id"] as? String,
                  got == expected else { return }
            DispatchQueue.main.async { self?.show(port: p) }
        }.resume()
    }

    private func show(port: Int) {
        pollTimer?.invalidate()
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1240, height: 840),
                         styleMask: [.titled, .closable, .miniaturizable, .resizable],
                         backing: .buffered, defer: false)
        w.center()
        w.title = appName
        w.minSize = NSSize(width: 900, height: 600)
        let conf = WKWebViewConfiguration()
        let web = WKWebView(frame: w.contentLayoutRect, configuration: conf)
        web.autoresizingMask = [.width, .height]
        w.contentView = web
        window = w
        webView = web
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(port)/")!))
        w.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func fail(_ message: String) {
        let alert = NSAlert()
        alert.messageText = appName
        alert.informativeText = message
        alert.alertStyle = .warning
        alert.runModal()
        NSApp.terminate(nil)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        serverProcess?.terminate()
    }
}

let delegate = HostDelegate()
NSApplication.shared.delegate = delegate
NSApplication.shared.setActivationPolicy(.regular)
NSApplication.shared.run()
'''

LAUNCHER_PY = """# -*- coding: utf-8 -*-\nimport os\nimport sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nfrom server.app import main\n\nif __name__ == "__main__":\n    main()\n"""

PLIST = {
    "CFBundleName": "__NAME__",
    "CFBundleDisplayName": "__NAME__",
    "CFBundleIdentifier": "com.examprep.__SLUG__",
    "CFBundleExecutable": "host",
    "CFBundleIconFile": "applet.icns",
    "CFBundlePackageType": "APPL",
    "CFBundleShortVersionString": "2.1.0",
    "CFBundleVersion": "1",
    "LSMinimumSystemVersion": "11.0",
    "NSHighResolutionCapable": True,
    "NSAppTransportSecurity": {
        "NSAllowsLocalNetworking": True,
        "NSExceptionDomains": {
            "127.0.0.1": {"NSExceptionAllowsInsecureHTTPLoads": True}
        },
    },
}

# payload 里不需要随包分发的内容
EXCLUDE_DIRS = {"extracted", "tools", ".git", ".venv", "__pycache__", ".pytest_cache"}
EXCLUDE_FILES = {
    "study.db", "runtime.json", "server.out.log", "server.log",
    "launcher.applescript",
}
EXCLUDE_SUFFIXES = (".app", ".command", ".bat", ".vbs", ".ps1", ".desktop", ".pyc")


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=900, **kw)


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return s or "examprep"


def check_env() -> list:
    problems = []
    if sys.platform != "darwin":
        problems.append("打包为 macOS .app 需要在 macOS 上运行（当前系统：%s）" % sys.platform)
    if not shutil.which("swiftc"):
        problems.append("未找到 swiftc：请安装 Xcode Command Line Tools（xcode-select --install）")
    try:
        import PyInstaller  # noqa: F401
    except Exception:
        problems.append("未找到 PyInstaller：请先执行 python3 -m pip install pyinstaller")
    return problems


def patch_study(path: Path) -> bool:
    """让后端从 EXAMPREP_HOME 读取可写数据根；已含则跳过（幂等）。"""
    text = path.read_text(encoding="utf-8")
    if "EXAMPREP_HOME" in text:
        return False
    old = 'ROOT = Path(__file__).resolve().parent.parent\n'
    new = ('# package_app.py 注入：打包后从包外可写目录读写数据\n'
           '_HOME = os.environ.get("EXAMPREP_HOME")\n'
           'ROOT = Path(_HOME).resolve() if _HOME else Path(__file__).resolve().parent.parent\n')
    if old not in text:
        raise SystemExit("无法注入数据根逻辑：%s 中未找到预期的 ROOT 定义" % path)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return True


def copy_payload(project: Path, dest: Path) -> None:
    for item in project.iterdir():
        name = item.name
        if name in EXCLUDE_DIRS or name in EXCLUDE_FILES:
            continue
        if name.endswith(EXCLUDE_SUFFIXES):
            continue
        target = dest / name
        if item.is_dir():
            shutil.copytree(
                item, target,
                ignore=shutil.ignore_patterns("*.pyc", "__pycache__", "study.db",
                                              "runtime.json", "*.log", ".DS_Store", "pages"),
            )
        elif item.is_file():
            shutil.copyfile(item, target)


def build_pyinstaller(payload: Path, work: Path) -> Path:
    """把 server/ 打成 onedir 可执行，返回产物目录（内含 examserver 与 _internal/）。"""
    src = work / "pysrc"
    server_dir = src / "server"
    server_dir.mkdir(parents=True, exist_ok=True)
    for py in ("app.py", "study.py"):
        shutil.copyfile(payload / "server" / py, server_dir / py)
    (server_dir / "__init__.py").write_text("", encoding="utf-8")
    (src / "launcher.py").write_text(LAUNCHER_PY, encoding="utf-8")

    dist = work / "dist"
    cmd = [
        sys.executable, "-m", "PyInstaller", "--onedir", "--noconfirm", "--clean",
        "--name", "examserver",
        "--distpath", str(dist),
        "--workpath", str(work / "build"),
        "--specpath", str(work / "spec"),
        "--paths", str(src),
        "--hidden-import", "server.study",
        str(src / "launcher.py"),
    ]
    print("$", " ".join(cmd), flush=True)
    proc = run(cmd)
    if proc.returncode != 0:
        raise SystemExit("PyInstaller 打包失败：\n" + (proc.stdout + proc.stderr)[-4000:])
    product = dist / "examserver"
    if not (product / "examserver").exists():
        raise SystemExit("PyInstaller 产物缺少可执行文件：%s" % (product / "examserver"))
    return product


def assemble(app: Path, name: str, payload: Path, runtime: Path,
             icon: Path | None, stage: Path, sign: bool, force: bool = False) -> list:
    messages = []
    if app.exists():
        if not force:
            raise SystemExit("输出已存在：%s（使用 --force 可替换）" % app)
        shutil.rmtree(app)
    contents = app / "Contents"
    macos = contents / "MacOS"
    resources = contents / "Resources"
    for d in (macos, resources):
        d.mkdir(parents=True, exist_ok=True)

    # Info.plist
    info = dict(PLIST)
    info["CFBundleName"] = name
    info["CFBundleDisplayName"] = name
    info["CFBundleIdentifier"] = "com.examprep." + slugify(name)
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))

    # 原生壳
    main_swift = stage / "main.swift"
    main_swift.write_text(SWIFT_MAIN, encoding="utf-8")
    host = macos / "host"
    cc = run(["swiftc", "-O", "-swift-version", "5", "-framework", "Cocoa",
              "-framework", "WebKit", str(main_swift), "-o", str(host)])
    if cc.returncode != 0:
        raise SystemExit("Swift 原生壳编译失败：\n" + (cc.stdout + cc.stderr)[-4000:])
    host.chmod(host.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    messages.append("原生窗口壳编译完成（WKWebView，不调用浏览器）")

    # 图标
    if icon and icon.exists():
        shutil.copyfile(icon, resources / "applet.icns")
    else:
        messages.append("警告：未找到 icon.icns，将使用系统默认图标")

    # 数据与运行时
    shutil.copytree(payload, resources / "payload")
    shutil.copytree(runtime, resources / "runtime")
    messages.append("Python 后端与题库已内嵌（成品不依赖系统 Python）")

    run(["xattr", "-cr", str(app)])
    if sign:
        sig = run(["codesign", "--force", "--deep", "--sign", "-", str(app)])
        if sig.returncode != 0:
            messages.append("签名失败：" + sig.stderr.strip())
        else:
            verify = run(["codesign", "--verify", str(app)])
            messages.append("ad-hoc 签名" + ("校验通过" if verify.returncode == 0 else "校验未通过"))
    else:
        messages.append("已跳过签名（--no-sign）")
    return messages


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="打包为单个 macOS .app（原生窗口）")
    ap.add_argument("project", help="备考项目目录")
    ap.add_argument("--out", default=None, help="输出 .app 路径，默认 <项目>/<应用名>.app")
    ap.add_argument("--name", default=None, help="应用名，默认取 config.json")
    ap.add_argument("--no-sign", action="store_true", help="跳过 ad-hoc 签名（调试用）")
    ap.add_argument("--keep-build", action="store_true", help="保留临时构建目录便于排障")
    ap.add_argument("--no-desktop", action="store_true", help="不复制到桌面")
    args = ap.parse_args(argv)

    problems = check_env()
    if problems:
        for p in problems:
            print("✗", p, file=sys.stderr)
        return 1

    project = Path(args.project).expanduser().resolve()
    if not (project / "config.json").exists():
        raise SystemExit("项目缺少 config.json：%s" % project)
    cfg = json.loads((project / "config.json").read_text(encoding="utf-8"))
    try:
        name = validate_app_name(args.name or cfg.get("app_name") or "备考小助手")
    except ValueError as exc:
        raise SystemExit(str(exc))
    app = Path(args.out).expanduser().resolve() if args.out else (project / (name + ".app"))
    if app.suffix != ".app":
        raise SystemExit("--out 必须以 .app 结尾")
    if app.exists() and not args.force:
        raise SystemExit("输出已存在：%s（使用 --force 可替换）" % app)

    print("打包：%s -> %s" % (project, app), flush=True)
    work = Path(tempfile.mkdtemp(prefix="examprep-build-"))
    payload = work / "payload"
    payload.mkdir(parents=True, exist_ok=True)
    stage = work / "stage"
    stage.mkdir(parents=True, exist_ok=True)

    try:
        copy_payload(project, payload)
        patched = patch_study(payload / "server" / "study.py")
        if patched:
            print("· 已注入包外数据根逻辑", flush=True)
        runtime = build_pyinstaller(payload, work)
        icon = project / "assets" / "icon" / "icon.icns"
        messages = assemble(app, name, payload, runtime, icon, stage, not args.no_sign, force=args.force)
        for m in messages:
            print("·", m, flush=True)

        if not args.no_desktop and sys.platform == "darwin":
            desktop = Path.home() / "Desktop" / app.name
            try:
                if desktop.exists() and not args.force:
                    print("· 桌面已有同名应用，未覆盖：%s（使用 --force 可替换）" % desktop, flush=True)
                else:
                    if desktop.exists():
                        shutil.rmtree(desktop)
                    shutil.copytree(app, desktop)
                    print("· 桌面快捷方式：%s" % desktop, flush=True)
            except Exception as exc:
                print("· 复制到桌面失败：%s" % exc, flush=True)

        size_mb = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) / 1024 / 1024
        print("\n完成：%s（约 %.1f MB）" % (app, size_mb), flush=True)
        print("双击 .app 打开原生窗口；数据保存在 ~/Library/Application Support/%s/" %
              cfg.get("app_id", "examprep-local"), flush=True)
        return 0
    finally:
        if args.keep_build:
            print("临时构建目录：%s" % work, flush=True)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
