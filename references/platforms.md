# Platforms, launchers, and native packaging

## What `scaffold.py` creates

The scaffold copies the portable app template (`start.py`, `server/`, `web/`)
and deterministic tools (`tools/`) into the destination. Running
`make_launcher.py` adds launch files and may create a desktop shortcut for the
current operating system.

| Platform | Files / behavior |
|---|---|
| All | `start.sh`, `start.bat`, `start.vbs`, `install_shortcut.ps1`, plus `.desktop` content where applicable |
| macOS | `.command` wrapper, signed `.app` applet when `osacompile` is available, optional Desktop copy |
| Windows | `.vbs` silent launch through `start.bat`, PowerShell shortcut creation |
| Linux | `.desktop` entry, with installation under `~/.local/share/applications` and Desktop when available |

The standard applet and `.command` wrappers open the system default browser.
They are not native windows. Use `package_app.py` when the user specifically
wants a native macOS window and no browser dependency.

## Standard runtime

`start.py` performs:

1. read `config.json` and any `data/runtime.json`;
2. test `/api/status` and compare `app_id` to avoid hijacking another app's port;
3. start `server/app.py` in the background if needed;
4. wait for readiness and open `http://127.0.0.1:<port>/` in the default browser;
5. print the LAN address when `host` is `0.0.0.0`.

Runtime files:

- `data/runtime.json` — port, PID, start time
- `data/server.out.log` — server output
- `data/server.log` — API errors and service log

## macOS native `.app`

```bash
python3 "<project>/tools/package_app.py" "<project>" \
  --out "<project>/<name>.app" --force
```

Build prerequisites:

- macOS 11+
- Xcode Command Line Tools (`swiftc`)
- PyInstaller (`python3 -m pip install pyinstaller`)

The build embeds:

```text
<name>.app/Contents/
├── Info.plist
├── MacOS/host                 # Swift/AppKit + WKWebView
└── Resources/
    ├── applet.icns
    ├── payload/               # web, data, content, config
    └── runtime/               # PyInstaller Python backend
```

The app uses an explicit localhost ATS exception rather than allowing arbitrary
loads. On first launch it copies the payload into
`~/Library/Application Support/<app_id>/`; later updates do not overwrite that
directory. Closing the last window terminates the bundled server. The bundle is
ad-hoc signed by default (`codesign --force --deep --sign -`), so first launch on
another Mac may require right-click Open or a fresh local signature.

## Windows and Linux native packaging

This repository does not ship a tested single-file native packager for Windows or
Linux. The standard `.bat`/`.vbs` or `.sh`/`.desktop` launchers remain the
supported path. Do not describe them as standalone native binaries.
