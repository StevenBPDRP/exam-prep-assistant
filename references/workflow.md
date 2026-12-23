# Detailed workflow and command reference

## 1. Scaffold

```bash
python3 scripts/scaffold.py \
  --dest "/absolute/path/to/app" \
  --name "Example Exam" \
  --brand-en "LOCAL EXAM DESK" \
  --preset blue-white \
  --layout desktop \
  --mark random
```

Useful options:

| Option | Purpose |
|---|---|
| `--preset` | `blue-white`, `scholar-green`, `ink-night`, `amber-warm`, `violet`, `slate` |
| `--brand "#1657c8"` | Override the preset primary color |
| `--dark` | Force the dark palette |
| `--colors-json '{"blue":"#..."}'` | Override selected CSS variables safely |
| `--layout mobile` | Write the mobile-first layout flag and `data-layout="mobile"` |
| `--lan` | Bind the service to `0.0.0.0` for a trusted local network |
| `--logo /path/file.png` | Build icons from the user's logo |
| `--no-icon` | Skip icon generation |
| `--no-launcher` | Skip launcher files (useful for tests) |
| `--no-desktop` | Do not create desktop shortcuts |
| `--force` | Allow a non-empty destination; preserves `data/` user state |

The template is copied from `template/`; deterministic tools are copied into
`<project>/tools/`. The generated project can be moved off this repository and
still be rebuilt with its bundled tools.

## 2. Ingest source files

```bash
python3 scripts/ingest.py /path/to/source-folder "/path/to/file.pdf" \
  --out "<project>/extracted" \
  --render-pages
```

- Text formats: `.md`, `.markdown`, `.txt`, `.text`
- Word: `.docx` (OOXML text and tables, standard library)
- PDF: PyMuPDF (`pip install pymupdf`) or Poppler `pdftotext`
- `--render-pages` writes PNG page images and needs PyMuPDF
- Low-text PDFs get `needs_ocr: true` in `manifest.json`
- Output files preserve page markers such as `<!-- p:3 -->`
- Same-stem inputs with different extensions are kept separate by appending the
  extension to the output filename

## 3. Convert source Markdown into app content

This is the semantic step. An agent or person reads `extracted/*.md` and writes:

- **Question bank input**: `qa.json` (or `.jsonl`) using
  [`data-model.md`](data-model.md). Include source page numbers when available.
- **Notes**: Markdown files under `<project>/content/<source-name>/`. Optionally add
  `_meta.json` to set the display name and chapter groups.

Do not invent missing answers. If the source is ambiguous, mark the question with
`"needs_review": true` and record what needs checking in the handoff.

## 4. Build the bank and note index

```bash
python3 "<project>/tools/build_bank.py" qa.json \
  --project "<project>" --title "Bank title" --stats

python3 "<project>/tools/build_notes.py" \
  --content "<project>/content" --stats
```

`build_bank.py` accepts JSON arrays, `{ "questions": [...] }` objects, or JSONL.
It validates fields, normalizes option keys and answers, skips exact duplicate
stems, creates missing topic entries, and writes:

- `<project>/data/bank/questions.json`
- `<project>/data/topics.json`

`build_notes.py` writes `<project>/content/index.json`.

## 5. Run the preflight check

```bash
python3 "<project>/tools/doctor.py" "<project>"
```

The check verifies required files, JSON parseability, starts the local server on
a temporary free port, calls the main read APIs, and checks the home page. It does
not overwrite `data/runtime.json`.

## 6. Launch

- Standard mode: run `python3 start.py` or the generated launcher.
- macOS applet: double-click `<name>.app` (created on macOS by `make_launcher.py`).
- Native package: run `tools/package_app.py` on macOS after installing PyInstaller
  and Xcode Command Line Tools.

## 7. Optional native macOS package

```bash
python3 "<project>/tools/package_app.py" "<project>" \
  --out "<project>/<name>.app" --no-desktop --force
```

The script builds a Swift/WKWebView host, bundles a PyInstaller one-directory
Python backend, embeds the app payload, and ad-hoc signs the result unless
`--no-sign` is passed. The generated `.app` does not require the user to install
Python or a browser.

Data written by the native app lives outside the signed bundle in:

```text
~/Library/Application Support/<app_id>/
```

## Layout modes

- `desktop`: three-column practice workspace, top navigation, persistent rail.
- `mobile`: single column, bottom tab bar, collapsible filter/status strip,
  safe-area spacing, 44 px touch targets, fullscreen answer sheet.

Mobile mode is a responsive web layout. It is not a mini-program project.
