#!/usr/bin/env python3
"""生成应用启动器与桌面快捷方式（macOS / Windows / Linux）。

会在项目里同时生成三个平台的启动文件，应用目录拷到别的系统也能直接用；
只有当前平台会额外做「安装」动作（macOS 编译 .app 并签名、Windows 建 .lnk、Linux 注册 .desktop）。

用法：
  python3 make_launcher.py --project <项目目录> [--name 备考小助手] [--no-desktop]
"""
from __future__ import annotations

import argparse
import json
import os
import plistlib
import platform
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from common import ensure_dir, validate_app_name

# ------------------------------------------------------------------ 模板
START_SH = """#!/bin/sh
# {name} 启动器（macOS / Linux）
cd "$(dirname "$0")" || exit 1
for PY in /usr/bin/python3 python3 python; do
  if command -v "$PY" >/dev/null 2>&1; then
    exec "$PY" start.py "$@"
  fi
done
echo "[{name}] Python 3 not found. Install it first: https://www.python.org/downloads/"
exit 1
"""

START_BAT = """@echo off
rem {name} launcher (Windows). Keep messages in English to avoid codepage issues.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 start.py
  goto :eof
)
where python >nul 2>nul
if %errorlevel%==0 (
  python start.py
  goto :eof
)
echo [{name}] Python 3 was not found.
echo Please install Python 3 from https://www.python.org/downloads/ and tick "Add to PATH".
pause
"""

START_VBS = """' {name} 静默启动器：双击不会弹出黑色命令行窗口
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = fso.GetParentFolderName(WScript.ScriptFullName)
' 用 Chr(34) 拼引号，避免 VBS 连续引号转义出错
Dim target
target = "cmd.exe /c " & Chr(34) & fso.BuildPath(sh.CurrentDirectory, "start.bat") & Chr(34)
sh.Run target, 0, False
"""

INSTALL_LNK_PS1 = r'''# Create a Windows desktop shortcut. Run directly or via make_launcher.py.
param([switch]$Force)
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath("Desktop")
$target = Join-Path $desktop '__APP_NAME_PSS__.lnk'
if ((Test-Path $target) -and -not $Force) {
  Write-Host "Shortcut already exists. Use -Force to overwrite: $target"
  exit 0
}
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut($target)
$lnk.TargetPath = "$env:WINDIR\System32\wscript.exe"
$lnk.Arguments = '"' + (Join-Path $project "start.vbs") + '"'
$lnk.WorkingDirectory = $project
$ico = Join-Path $project "assets\icon\icon.ico"
if (Test-Path $ico) { $lnk.IconLocation = "$ico,0" }
$lnk.Description = '__APP_NAME_PSS__'
$lnk.Save()
Write-Host "Shortcut created on Desktop: $target"
'''

LINUX_DESKTOP = """[Desktop Entry]
Type=Application
Name={name}
Comment={comment}
Exec="{project}/start.sh"
Icon={icon}
Terminal=false
Categories=Education;
StartupNotify=false
"""

MAC_APPLET = """on run
	set appDir to {project}
	try
		do shell script "/bin/sh " & quoted form of (appDir & "/start.sh")
	on error errMsg number errNum
		set detail to ""
		try
			set detail to do shell script "/usr/bin/tail -n 20 " & quoted form of (appDir & "/data/server.out.log") & " 2>/dev/null"
		end try
		set msg to "启动失败（错误 " & errNum & "）：" & errMsg
		if detail is not "" then set msg to msg & return & return & detail
		display dialog msg buttons {{"好"}} default button 1 with title {name} with icon caution
	end try
end run
"""

MAC_COMMAND = """#!/bin/zsh
cd "$(dirname "$0")" || exit 1
/bin/sh ./start.sh
"""



def apple_quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def run(cmd: list, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180, **kw)


def chmod_x(path: Path) -> None:
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def load_config(project: Path) -> dict:
    try:
        return json.loads((project / "config.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def write_common(project: Path, name: str) -> None:
    (project / "start.sh").write_text(START_SH.format(name=name), encoding="utf-8")
    chmod_x(project / "start.sh")
    ascii_name = re.sub(r"[^A-Za-z0-9 _-]+", "", name).strip() or "ExamPrep"
    (project / "start.bat").write_bytes(START_BAT.format(name=ascii_name).encode("ascii", errors="replace"))
    (project / "start.vbs").write_text(START_VBS.format(name=name), encoding="utf-8")
    ps_name = name.replace("'", "''")
    (project / "install_shortcut.ps1").write_bytes(
        b"\xef\xbb\xbf" + INSTALL_LNK_PS1.replace("__APP_NAME_PSS__", ps_name).encode("utf-8")
    )


def build_mac(project: Path, name: str, want_desktop: bool, force: bool = False) -> list:
    messages = []
    command = project / f"{name}.command"
    command.write_text(MAC_COMMAND, encoding="utf-8")
    chmod_x(command)

    if not shutil.which("osacompile"):
        messages.append("未找到 osacompile，已生成 .command 与 start.sh，可用它们启动")
        return messages

    source = project / "assets" / "launcher.applescript"
    ensure_dir(source.parent)
    source.write_text(
        MAC_APPLET.format(project=apple_quote(str(project)), name=apple_quote(name)),
        encoding="utf-8",
    )
    app = project / f"{name}.app"
    if app.exists():
        if not force:
            messages.append(f"项目内已有 {app.name}，未覆盖；使用 --force 可替换")
            return messages
        shutil.rmtree(app)
    proc = run(["osacompile", "-o", str(app), str(source)])
    if proc.returncode != 0:
        messages.append(f"编译 .app 失败：{proc.stderr.strip()}；可先用 .command 启动")
        return messages

    info_path = app / "Contents" / "Info.plist"
    info = plistlib.loads(info_path.read_bytes())
    info["CFBundleName"] = name
    info["CFBundleDisplayName"] = name
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "local"
    info["CFBundleIdentifier"] = f"com.examprep.{slug}"
    info["CFBundleIconFile"] = "applet"
    info_path.write_bytes(plistlib.dumps(info))

    icon = project / "assets" / "icon" / "icon.icns"
    if icon.exists():
        shutil.copyfile(icon, app / "Contents" / "Resources" / "applet.icns")

    # 关键：Info.plist 改过之后签名会失效，Apple Silicon 上会直接拒绝启动
    run(["xattr", "-cr", str(app)])
    sign = run(["codesign", "--force", "--deep", "--sign", "-", str(app)])
    if sign.returncode != 0:
        messages.append(f"签名失败：{sign.stderr.strip()}")
    else:
        check = run(["codesign", "--verify", str(app)])
        messages.append(".app 已生成并完成 ad-hoc 签名" + ("（校验通过）" if check.returncode == 0 else ""))

    if want_desktop:
        desktop = Path.home() / "Desktop"
        target = desktop / f"{name}.app"
        try:
            if target.exists() and not force:
                messages.append(f"桌面已有同名应用，未覆盖：{target}（使用 --force 可替换）")
                return messages
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(app, target)
            messages.append(f"桌面快捷方式：{target}")
        except Exception as exc:
            messages.append(f"复制到桌面失败：{exc}")
    return messages


def install_windows(project: Path, name: str, want_desktop: bool, force: bool = False) -> list:
    messages = ["已生成 start.bat / start.vbs / install_shortcut.ps1"]
    if platform.system() != "Windows":
        messages.append("当前不是 Windows，未创建 .lnk；在 Windows 上运行 install_shortcut.ps1 即可生成桌面快捷方式")
        return messages
    if want_desktop:
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if not ps:
            messages.append("找不到 PowerShell，请手动运行 install_shortcut.ps1")
            return messages
        cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
               str(project / "install_shortcut.ps1")]
        if force:
            cmd.append("-Force")
        proc = run(cmd)
        messages.append("桌面快捷方式已创建" if proc.returncode == 0 else f"创建快捷方式失败：{proc.stderr.strip()}")
    return messages


def install_linux(project: Path, name: str, want_desktop: bool, force: bool = False) -> list:
    icon = project / "assets" / "icon" / "icon-256.png"
    desktop_file = project / f"{name}.desktop"
    desktop_file.write_text(
        LINUX_DESKTOP.format(
            name=name,
            comment="本地备考：答题、错题本、笔记",
            project=project,
            icon=icon if icon.exists() else "",
        ),
        encoding="utf-8",
    )
    chmod_x(desktop_file)
    messages = [f"已生成 {desktop_file.name}"]
    if platform.system() != "Linux":
        messages.append("当前不是 Linux，未注册桌面项；在 Linux 上把该 .desktop 复制到 ~/Desktop 并 chmod +x 即可")
        return messages
    if want_desktop:
        for target_dir in (Path.home() / "Desktop", Path.home() / ".local" / "share" / "applications"):
            try:
                ensure_dir(target_dir)
                target = target_dir / desktop_file.name
                if target.exists() and not force:
                    messages.append(f"已存在，未覆盖：{target}（使用 --force 可替换）")
                    continue
                shutil.copyfile(desktop_file, target)
                chmod_x(target)
                if shutil.which("gio"):
                    run(["gio", "set", str(target), "metadata::trusted", "true"])
                messages.append(f"已安装到 {target}")
            except Exception as exc:
                messages.append(f"写入 {target_dir} 失败：{exc}")
    return messages


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成启动器与桌面快捷方式")
    ap.add_argument("--project", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--no-desktop", action="store_true")
    ap.add_argument("--force", action="store_true", help="覆盖已有的同名桌面快捷方式")
    args = ap.parse_args(argv)

    project = Path(args.project).expanduser().resolve()
    if not project.exists():
        raise SystemExit(f"项目目录不存在：{project}")
    try:
        name = validate_app_name(args.name or load_config(project).get("app_name") or "备考小助手")
    except ValueError as exc:
        raise SystemExit(str(exc))
    want_desktop = not args.no_desktop
    force = args.force

    write_common(project, name)
    print("已写入 start.sh / start.bat / start.vbs / install_shortcut.ps1")

    system = platform.system()
    if system == "Darwin":
        messages = build_mac(project, name, want_desktop, force)
        messages += install_windows(project, name, want_desktop=False, force=force)
        messages += install_linux(project, name, want_desktop=False, force=force)
    elif system == "Windows":
        messages = install_windows(project, name, want_desktop, force)
        messages += install_linux(project, name, want_desktop=False, force=force)
    else:
        messages = install_linux(project, name, want_desktop, force)

    for line in messages:
        print("·", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
