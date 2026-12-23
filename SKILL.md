---
name: exam-prep-assistant
description: Build a private, local-first exam-practice app from study materials such as PDFs, DOCX files, Markdown, text, notes, or question sets. Use for offline quiz apps, question-bank generation, note readers, wrong-answer books, weak-topic review, and local desktop/mobile exam prep. Do not use to find pirated or paid materials, run proctored exams, grade multiple users, or build a hosted SaaS quiz platform. Also known as 备考小助手 / 离线刷题 / 题库生成 / 错题本.
license: MIT
metadata:
  version: "2.1.0"
  short-description: Build a local-first exam-practice app from study material
---

# Exam Prep Assistant

Turn user-provided study material into a standalone local quiz application with a
question bank, notes, wrong-answer book, favorites, weak-topic analysis, desktop
and mobile layouts, and optional launchers or a native macOS `.app`.

The generated app runs offline and does not require an AI client at runtime. The
scripts use only the Python standard library; optional PDF and macOS packaging
dependencies are needed only during preparation or packaging.

## Inputs and defaults

| Input | Default / rule |
|---|---|
| App name | `备考小助手` when omitted; pass with `--name` |
| Source files | Required. Ask for the user's files; never silently substitute sample data |
| Layout | `desktop`; use `--layout mobile` only when the user mentions phone/mobile |
| Theme | `blue-white`; use a matching preset or `--brand` when specified |
| Logo | If the user did not provide one, ask once whether they want to supply one; otherwise continue with a generated geometric icon |
| LAN access | Off by default; enable `--lan` only for an explicit phone-on-same-network request |
| Native macOS app | Standard launchers by default; build a native WKWebView `.app` only when explicitly requested |

Do not stall the workflow to ask for theme, layout, or an English subtitle. Apply
the defaults above and mention them in the handoff.

## Workflow

Run commands from the repository root unless noted otherwise. Replace placeholder
paths with absolute paths where practical.

### 1. Scaffold the app

```bash
python3 scripts/scaffold.py --dest "<target-dir>" --name "<app-name>" \
  [--preset blue-white|scholar-green|ink-night|amber-warm|violet|slate] \
  [--brand "#1657c8"] [--layout desktop|mobile] [--lan] \
  [--logo "/path/to/logo.png"] [--force] [--no-desktop]
```

The destination must be empty unless `--force` is supplied. `--force` refreshes
template files and tools but does not delete existing `data/` learning records.
Desktop shortcut replacement also requires `--force`.

### 2. Normalize the source material

```bash
python3 scripts/ingest.py <source-files-or-folders...> --out "<target-dir>/extracted" \
  [--render-pages]
```

`ingest.py` reads PDF, DOCX, Markdown, and TXT. PDF text extraction needs
`pymupdf` or Poppler `pdftotext`; scanned PDFs are flagged `needs_ocr`. Keep page
markers and source paths so extracted questions can be traced back to the source.
If the user gives web material, save it first as Markdown with title and URL, then
ingest that file. Do not treat a chat summary as the source of truth.

### 3. Structure questions and notes

Read the normalized Markdown and classify each source as practice material,
explanatory notes, or both.

- For practice material, write question objects to `qa.json` using the schema in
  [`references/data-model.md`](references/data-model.md). Extract only what is
  supported by the source. If an answer or explanation is missing or uncertain,
  leave it empty and set `needs_review: true`; never invent one.
- For explanatory material, copy Markdown into `<target-dir>/content/<source>/`.
  Add `_meta.json` when display names or group labels are useful.

### 4. Build and verify

```bash
python3 "<target-dir>/tools/build_bank.py" qa.json --project "<target-dir>" \
  --title "<bank title>" --stats
python3 "<target-dir>/tools/build_notes.py" --content "<target-dir>/content" --stats
python3 "<target-dir>/tools/doctor.py" "<target-dir>"
```

`build_bank.py` validates fields, normalizes options and answers, removes exact
duplicate stems, and creates topic metadata. `build_notes.py` creates the note
index. `doctor.py` checks required files, JSON validity, the local API, and the
home page. Fix reported issues before delivery.

### 5. Package only when requested

For a genuine single macOS application window, with no default browser handoff:

```bash
python3 "<target-dir>/tools/package_app.py" "<target-dir>" \
  [--out "<target-dir>/<name>.app"] [--name "<app-name>"] \
  [--force] [--no-sign] [--keep-build] [--no-desktop]
```

This requires macOS, Xcode Command Line Tools (`swiftc`), and PyInstaller on the
build machine. The resulting `.app` bundles its Python backend and uses WKWebView.
Its writable data lives in `~/Library/Application Support/<app_id>/`.

## Handoff checklist

Report these items briefly:

1. question count, note count, and any `needs_review` items;
2. where learning state is stored (`<target-dir>/data/study.db`);
3. how to launch the app and its delivery mode (standard or native; desktop or mobile);
4. theme/layout defaults applied;
5. any OCR, missing-source, or packaging limitation that still needs attention.

For a native macOS build, also report the `.app` path, approximate size, data
directory, and that signing is ad-hoc unless the user supplied a real identity.

## Guardrails

- Use only material the user is entitled to process. Do not source pirated
  textbooks, paid past papers, or unclear material.
- Default the HTTP service to `127.0.0.1`. `--lan` binds `0.0.0.0` and has no
  authentication: enable it only for a trusted local network and state that risk.
- Scripts do not upload files, send telemetry, or call external APIs. Optional AI
  features in `config.json` remain disabled unless the user configures them.
- Do not expose `data/study.db` as a prebuilt artifact; the local server creates it
  on first use.
- Mobile support here is a responsive web layout, not a WeChat mini-program
  project. Do not claim to generate WXML/WXSS or a mini-program package.
- When the user asks for a native Windows or Linux single-file executable, explain
  that this repository provides launchers for those platforms, not a tested native
  single-file packager.

## References

- [`references/workflow.md`](references/workflow.md) — detailed commands and modes
- [`references/data-model.md`](references/data-model.md) — question schema, note layout, API
- [`references/design.md`](references/design.md) — themes, colors, logo behavior
- [`references/mobile.md`](references/mobile.md) — mobile layout and acceptance checks
- [`references/platforms.md`](references/platforms.md) — launchers, native packaging, data paths
- [`references/troubleshooting.md`](references/troubleshooting.md) — common failures and fixes
