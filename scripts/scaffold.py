#!/usr/bin/env python3
"""Create a standalone, local-first exam-practice application project.

Example:
    python3 scripts/scaffold.py --dest ~/Desktop/demo-exam --name "Demo Exam" \
        --preset blue-white --mark random

The generated app bundles the runtime template and copies the deterministic
content tools into <project>/tools. It does not require an AI client at runtime.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
import sys
import uuid
import zlib
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = SKILL_DIR / "template"
SCRIPTS = SKILL_DIR / "scripts"

sys.path.insert(0, str(SCRIPTS))
from apply_theme import PRESETS  # noqa: E402
from common import ensure_dir, utf8_env, validate_app_name  # noqa: E402

PROJECT_TOOLS = (
    "common.py",
    "ingest.py",
    "build_bank.py",
    "build_notes.py",
    "apply_theme.py",
    "make_icon.py",
    "make_launcher.py",
    "package_app.py",
    "doctor.py",
)
IGNORE_NAMES = shutil.ignore_patterns(".DS_Store", "__pycache__", "*.pyc")


def call(script: str, *args) -> int:
    cmd = [sys.executable, str(SCRIPTS / script), *args]
    print("\n$", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.call(cmd, env=utf8_env())


def copy_template(dest: Path) -> None:
    if not TEMPLATE_DIR.is_dir():
        raise SystemExit(f"模板目录缺失：{TEMPLATE_DIR}")
    if not (TEMPLATE_DIR / "start.py").is_file() or not (TEMPLATE_DIR / "server").is_dir():
        raise SystemExit(f"模板目录不完整：{TEMPLATE_DIR}")
    for item in TEMPLATE_DIR.iterdir():
        if item.name in {".DS_Store", "__pycache__"} or item.suffix == ".pyc":
            continue
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True, ignore=IGNORE_NAMES)
        elif item.is_file():
            ensure_dir(target.parent)
            shutil.copy2(item, target)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成备考应用项目")
    ap.add_argument("--dest", required=True, help="项目目录（不存在则创建）")
    ap.add_argument("--name", default="备考小助手")
    ap.add_argument("--brand-en", default="LOCAL EXAM DESK")
    ap.add_argument("--port", type=int, default=None, help="默认按应用名分配 8700-8799")
    ap.add_argument("--source-name", default="本地资料")
    ap.add_argument("--knowledge-note", default="本地整理的笔记章节")
    ap.add_argument("--preset", default="blue-white", choices=sorted(PRESETS))
    ap.add_argument("--brand", default=None, help="自定义主色，例如 #1657c8")
    ap.add_argument("--dark", action="store_true")
    ap.add_argument("--colors-json", default=None)
    ap.add_argument("--logo", default=None, help="用户提供的 logo（png/jpg/svg 等）")
    ap.add_argument("--mark", default="random")
    ap.add_argument("--no-launcher", action="store_true")
    ap.add_argument("--no-desktop", action="store_true")
    ap.add_argument("--no-icon", action="store_true")
    ap.add_argument(
        "--layout", default="desktop", choices=("desktop", "mobile"),
        help="版式：desktop 桌面优先；mobile 手机优先（手机浏览器 / 小程序 web-view）",
    )
    ap.add_argument(
        "--lan", action="store_true",
        help="允许同一局域网内的手机访问；服务绑 0.0.0.0 并打印局域网地址",
    )
    ap.add_argument("--force", action="store_true", help="目标目录非空时仍继续（不删除已有学习数据）")
    args = ap.parse_args(argv)

    try:
        name = validate_app_name(args.name)
    except ValueError as exc:
        raise SystemExit(str(exc))
    if args.port is not None and not (1 <= args.port <= 65535):
        raise SystemExit("--port 必须在 1–65535 之间")

    dest = Path(args.dest).expanduser().resolve()
    if dest.exists() and any(dest.iterdir()) and not args.force:
        raise SystemExit(f"目录非空：{dest}\n如需覆盖请加 --force（已有 data/ 里的学习记录不会被删除）")
    ensure_dir(dest)

    print(f"目标目录：{dest}")
    copy_template(dest)

    # Keep deterministic build tools with the project so it can be rebuilt later
    # without the skill repository or an AI client.
    tools = ensure_dir(dest / "tools")
    for filename in PROJECT_TOOLS:
        source = SCRIPTS / filename
        if source.is_file():
            shutil.copy2(source, tools / filename)

    for sub in ("data/bank", "data/pages", "content", "assets", "extracted"):
        ensure_dir(dest / sub)

    port = args.port if args.port is not None else 8700 + zlib.crc32(name.encode("utf-8")) % 90
    brand = args.brand or PRESETS[args.preset]["brand"]
    dark = bool(args.dark or PRESETS[args.preset].get("dark"))
    config = {
        "app_id": "examprep-" + uuid.uuid4().hex[:12],
        "app_name": name,
        "brand_en": args.brand_en,
        "port": port,
        "source_name": args.source_name,
        "knowledge_note": args.knowledge_note,
        "layout": args.layout,
        "host": "0.0.0.0" if args.lan else "127.0.0.1",
        "theme": {"preset": args.preset, "brand": brand, "dark": dark},
        "ai": {"enabled": False, "base_url": "", "model": "", "api_key": "local", "timeout_sec": 60},
        "study": {"auto_resolve_wrong": True},
    }
    (dest / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    index = dest / "web" / "index.html"
    html_text = index.read_text(encoding="utf-8")
    html_text = (
        html_text.replace("__APP_NAME__", html.escape(name))
        .replace("__BRAND_EN__", html.escape(args.brand_en))
        .replace("__LAYOUT__", args.layout)
    )
    index.write_text(html_text, encoding="utf-8")

    app_config = {
        "name": name,
        "sourceName": args.source_name,
        "knowledgeNote": args.knowledge_note,
        "allowSync": False,
    }
    (dest / "web" / "app-config.js").write_text(
        "window.APP_META = " + json.dumps(app_config, ensure_ascii=False, indent=2) + ";\n",
        encoding="utf-8",
    )

    theme_args = [str(dest), "--preset", args.preset]
    if args.brand:
        theme_args += ["--brand", args.brand]
    if args.dark:
        theme_args += ["--dark"]
    if args.colors_json:
        theme_args += ["--json", args.colors_json]
    if call("apply_theme.py", *theme_args) != 0:
        raise SystemExit("主题生成失败")

    if not args.no_icon:
        icon_args = ["--out", str(dest / "assets" / "icon"), "--brand", brand, "--mark", args.mark]
        if args.logo:
            icon_args += ["--logo", args.logo]
        if call("make_icon.py", *icon_args) != 0:
            raise SystemExit("图标生成失败")
        favicon = dest / "assets" / "icon" / "favicon.svg"
        if favicon.exists():
            shutil.copyfile(favicon, dest / "web" / "favicon.svg")

    if not args.no_launcher:
        launcher_args = ["--project", str(dest), "--name", name]
        if args.no_desktop:
            launcher_args.append("--no-desktop")
        if args.force:
            launcher_args.append("--force")
        if call("make_launcher.py", *launcher_args) != 0:
            raise SystemExit("启动器生成失败")

    print("\n完成。接下来：")
    print(f"  1) 解析资料：python3 {dest/'tools'/'ingest.py'} <资料> --out {dest/'extracted'}")
    print(f"  2) 生成题库：python3 {dest/'tools'/'build_bank.py'} <题目json> --project {dest}")
    print(f"  3) 生成笔记索引：python3 {dest/'tools'/'build_notes.py'} --content {dest/'content'}")
    print(f"  4) 自检：python3 {dest/'tools'/'doctor.py'} {dest}")
    print("  5) 启动：双击项目根目录下的启动器（.app / .command / .vbs / .desktop）")
    if args.layout == "mobile":
        print("\n已启用手机优先版式：底部标签栏、单列题目、44px 触控目标、全屏答题卡。")
        if args.lan:
            print("已允许局域网访问：手机与电脑接同一 Wi-Fi，用启动器打印的局域网地址打开。")
        else:
            print("当前仅本机可访问；要在手机上打开，重新生成时加 --lan，或用浏览器设备模拟器预览。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
