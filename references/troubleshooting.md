# Troubleshooting

## General checks

```bash
python3 "<project>/tools/doctor.py" "<project>"
```

Inspect `data/server.log` for API errors and `data/server.out.log` for startup
output. Use a fresh port in `config.json` if another local app owns the configured
one. `start.py` verifies `app_id` before opening a port, so a foreign service on
the same port should not be mistaken for this app.

The generated app needs Python 3.9+ for its standard launcher. The browser UI,
question bank, and note reader have no external network dependency.

## PDF parsing

`ingest.py` uses PyMuPDF first, then Poppler `pdftotext`.

```bash
python3 -m pip install pymupdf
# or
brew install poppler          # macOS
sudo apt install poppler-utils  # Debian/Ubuntu
```

If a PDF has no text layer, `manifest.json` marks `needs_ocr: true` and the
command prints a warning. Run OCR separately and ingest the resulting text, or
render pages with `--render-pages` for visual review (requires PyMuPDF).

## Page screenshots

The source-image endpoint expects cached files named
`data/pages/<question-id>-p<page>.png`. The page list comes from `source_pages`
in `qa.json`. If an endpoint returns 404, generate or copy the corresponding PNG
and reload the app.

## macOS `.app` applet will not open

The standard `.app` is an AppleScript applet; changing `Info.plist` without
re-signing can make it fail on Apple Silicon. Try:

```bash
xattr -cr "Example Exam.app"
codesign --force --deep --sign - "Example Exam.app"
codesign --verify "Example Exam.app"
```

Use the `.command` file as a fallback; both the applet and `.command` open the
default browser.

## macOS native package issues

- Missing `swiftc`: install Xcode Command Line Tools.
- Missing PyInstaller: `python3 -m pip install pyinstaller`.
- "Service did not become ready": check
  `~/Library/Application Support/<app_id>/data/server.out.log`.
- Blank window after bundling: confirm `Contents/Resources/payload/web/index.html`
  exists and `data/runtime.json` reports a valid port.
- Data does not travel with the `.app`: native data intentionally lives in
  `~/Library/Application Support/<app_id>/`.
- `--force` is required to replace an existing output path or desktop copy.

## Windows launch shortcut

`start.vbs` launches `start.bat` hidden. If PowerShell shortcut creation is blocked
by policy, copy `start.vbs` to the Desktop manually and create a shortcut to it.
The PowerShell helper honours `-Force` before replacing an existing shortcut.

## Linux launcher

The `.desktop` file uses an absolute `Exec` path to `start.sh`. If a desktop
environment does not show it, verify `Type=Application`, `Terminal=false`, and the
icon path. Without a graphical session, run `./start.sh` directly.

## Phone / LAN access

If a phone cannot open the LAN URL:

1. scaffold with `--layout mobile --lan`;
2. confirm both devices are on the same trusted Wi-Fi network;
3. confirm the computer firewall allows the port;
4. use the IP printed by `start.py` or the computer's current LAN address;
5. do not use a public tunnel or port-forwarding without adding authentication,
   which this project does not provide.

If the phone still shows the desktop layout, check that `web/index.html` contains
`data-layout="mobile"`; changing `config.json` alone does not rewrite the HTML.

## Deliberate safety behavior

- A non-empty scaffold destination requires `--force`.
- `--force` does not delete existing `data/` records.
- Desktop shortcut replacement requires `--force`.
- `doctor.py` starts its test server with `--no-runtime-file` and does not delete
  an existing `data/runtime.json`.
- The server rejects request bodies over 1 MB and sends a restrictive CSP.
