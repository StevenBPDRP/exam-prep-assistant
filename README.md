# Exam Prep Assistant

<p>
  <img src="assets/icon.png" width="88" align="right" alt="Exam Prep Assistant icon">
  <strong>Turn scattered study material into a private, local-first quiz app.</strong><br>
  A portable AI skill and deterministic Python toolkit for PDF, DOCX, Markdown, TXT, notes, and question sets.
</p>

[简体中文](README.zh-CN.md) · [Skill instructions](SKILL.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-1657c8)
![Runtime offline](https://img.shields.io/badge/runtime-offline-177b50)
![License MIT](https://img.shields.io/badge/license-MIT-b45309)

Exam Prep Assistant generates a standalone application with a question bank, note reader, wrong-answer book, favorites, weak-topic review, desktop/mobile layouts, launchers, and optional native macOS packaging.

It is designed around two layers:

- **A skill layer** (`SKILL.md` + `references/`) that tells an AI agent how to scaffold the app, normalize material, extract questions responsibly, and verify the result.
- **A deterministic layer** (`scripts/` + `template/`) that builds, tests, serves, and packages the local application without an AI client at runtime.

The generated application does not require an account, a cloud service, or an internet connection. The default HTTP service listens only on `127.0.0.1`.

## What you get

| Area | Included |
|---|---|
| Input | PDF, DOCX, Markdown, TXT; page markers; scan/OCR warnings |
| Question bank | Schema validation, answer/option normalization, exact deduplication, automatic topics/tags |
| Study features | Practice, wrong-answer book, favorites, weak-topic analysis, local progress |
| Notes | Markdown reader with chapter groups, generated headings/TOC, local note index |
| Interface | Desktop three-column layout; mobile-first single-column layout with safe areas |
| Presentation | Six flat themes, custom brand color, generated PNG/ICNS/ICO/SVG icons, no gradients |
| Delivery | Cross-platform launchers, desktop shortcuts, optional native macOS WKWebView `.app` |
| Verification | Preflight doctor, unit tests, end-to-end workflow test, GitHub Actions CI |

## How it works

![Architecture diagram](assets/architecture.svg)

1. `scaffold.py` copies the app template and deterministic tools into a project folder.
2. `ingest.py` normalizes source files to Markdown and flags PDFs without a text layer.
3. An AI agent or person reads the normalized Markdown, writes `qa.json`, and organizes notes under `content/`.
4. `build_bank.py` and `build_notes.py` produce the question bank and note index.
5. `doctor.py` checks files, JSON, the local HTTP API, and the home page.

The semantic step never fabricates a missing answer: uncertain items are marked `needs_review`.

## Quick start

### Requirements

- Python **3.9+**
- Optional PDF extraction: `python3 -m pip install pymupdf` or Poppler `pdftotext`
- Optional macOS native packaging: Xcode Command Line Tools (`swiftc`) and `pyinstaller`
- No third-party Python packages are required for the standard app runtime

### Build the bundled demo

```bash
python3 examples/build_demo.py --dest .demo/exam-prep
python3 .demo/exam-prep/start.py
```

The demo builds a six-question bank, a three-chapter note set, and an extraction manifest. It is created under `.demo/`, which is ignored by Git.

### Build your own app

```bash
# 1. Create the standalone project
python3 scripts/scaffold.py --dest "$HOME/Desktop/My Exam" --name "My Exam" \
  --preset blue-white --mark book

# 2. Normalize source material
python3 scripts/ingest.py "$HOME/Documents/exam-materials" \
  --out "$HOME/Desktop/My Exam/extracted" --render-pages

# 3. Structure content with an AI agent (or manually):
#    - write questions to qa.json using references/data-model.md
#    - copy notes into content/

# 4. Build and verify
python3 "$HOME/Desktop/My Exam/tools/build_bank.py" qa.json \
  --project "$HOME/Desktop/My Exam" --title "My Exam Bank" --stats
python3 "$HOME/Desktop/My Exam/tools/build_notes.py" \
  --content "$HOME/Desktop/My Exam/content" --stats
python3 "$HOME/Desktop/My Exam/tools/doctor.py" "$HOME/Desktop/My Exam"
```

Run `python3 "$HOME/Desktop/My Exam/start.py"` or use the generated launcher.

## Use as an AI skill

Copy this repository folder into the skill directory used by your agent (for example, `~/.codex/skills/exam-prep-assistant`), keeping `SKILL.md`, `references/`, `scripts/`, and `template/` together.

Example prompt:

```text
Use $exam-prep-assistant to turn the PDFs and notes in ~/Documents/finance-prep
into a local offline quiz app named "Finance Prep". Keep it desktop-first,
use the blue-white theme, and mark any uncertain answers for review.
```

The skill frontmatter is deliberately concise for discovery. Detailed commands and constraints live in `references/` and are loaded only when needed. The UI is currently Simplified Chinese; question and note content may be in any language.

## Repository layout

```text
exam-prep-assistant/
├── SKILL.md                  # Agent entrypoint and workflow
├── README.md / README.zh-CN.md
├── template/                 # Auditable app template (server, web, launcher)
├── scripts/
│   ├── scaffold.py           # Copy template, config, theme, icon, launcher
│   ├── ingest.py             # PDF/DOCX/MD/TXT -> normalized Markdown
│   ├── build_bank.py         # Validate, dedupe, tag, write question bank
│   ├── build_notes.py        # Build note index and heading anchors
│   ├── apply_theme.py        # Flat theme variables from a primary color
│   ├── make_icon.py          # PNG / ICNS / ICO / SVG generation
│   ├── make_launcher.py      # Platform launch files and shortcuts
│   ├── package_app.py        # Native macOS WKWebView .app builder
│   ├── doctor.py             # Project and HTTP preflight
│   └── common.py             # Shared helpers
├── references/               # Progressive-disclosure guidance for agents
├── examples/                 # Demo questions, notes, material, one-command demo
├── tests/                    # unittest-based unit and end-to-end tests
├── assets/                   # Repository icon and architecture diagram
└── .github/                  # CI, issue templates, PR template
```

## Security and privacy

- **Localhost by default:** the app server binds to `127.0.0.1`.
- **Explicit LAN mode:** `--lan` binds `0.0.0.0` for a phone on the same network. It has **no authentication or user isolation**; use it only on a trusted private network and never expose it to the internet.
- **No telemetry or uploads:** the build scripts do not send data anywhere. The optional AI hook in `config.json` is disabled by default.
- **Browser hardening:** imported note HTML is sanitized in the browser; responses include a restrictive Content Security Policy, `X-Frame-Options: DENY`, `nosniff`, and `no-referrer`.
- **Input hardening:** request bodies are capped at 1 MB; static-file traversal is blocked; DOCX XML expansion is capped.
- **Safe overwrite behavior:** non-empty destinations, existing desktop apps, and existing package outputs require `--force`. Existing `data/` study state is not deleted by re-scaffolding.

See [SECURITY.md](SECURITY.md) for the threat model and reporting guidance.

## Optional native macOS app

When the user explicitly wants a single app window with no browser handoff:

```bash
python3 "$HOME/Desktop/My Exam/tools/package_app.py" "$HOME/Desktop/My Exam" \
  --out "$HOME/Desktop/My Exam/My Exam.app" --force --no-desktop
```

The builder compiles a Swift/AppKit + WKWebView host, bundles a PyInstaller Python backend, embeds the web/data payload, and applies an ad-hoc signature. The app stores writable data in `~/Library/Application Support/<app_id>/`; closing the last window stops the bundled server.

Windows and Linux use the generated launch files; this repository does not currently ship a tested native single-file packager for those platforms.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The test suite covers:

- end-to-end demo scaffold, ingest, bank build, note index, and doctor;
- question deduplication and string tags;
- `--force` preservation of existing data;
- logo-to-ICNS/ICO generation;
- flat theme validation;
- CSP and static-path traversal protection;
- Python/JavaScript syntax and repository hygiene.

CI runs on Ubuntu and macOS with Python 3.10–3.13. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Current limitations

- The generated UI text is Simplified Chinese; content can be multilingual.
- Mobile mode is a responsive web app, not a WeChat mini-program project.
- Native single-window packaging is macOS-only.
- PDF extraction needs PyMuPDF or Poppler; scanned PDFs require an OCR step.
- Semantic question extraction is performed by an agent or person; the deterministic scripts validate and build rather than guess answers.

## License

MIT — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
