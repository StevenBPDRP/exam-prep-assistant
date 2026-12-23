# Contributing

Thanks for improving Exam Prep Assistant.

## Development setup

1. Use Python 3.10+ (the runtime still supports Python 3.9).
2. No Python dependencies are required for tests.
3. Optional: install `pymupdf` to exercise PDF extraction and `pyinstaller` to try
   macOS packaging.

Run the test suite:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

## Design principles

- Keep the standard runtime dependency-free.
- Keep `SKILL.md` concise; move conditional detail into `references/`.
- Keep `template/` directly readable in Git instead of hiding it in a zip archive.
- Do not invent question answers or silently drop uncertain content.
- Keep the default server bound to `127.0.0.1`; LAN exposure must remain opt-in.
- Do not add telemetry, external assets, or runtime network calls.
- Keep UI layers flat: solid colors, thin borders, no gradient backgrounds.

## Changing bundled assets

Before updating KaTeX or Marked:

1. keep the minified assets local in `template/web/vendor/`;
2. update the version and copyright text in
   `template/web/vendor/LICENSES.txt`;
3. update `THIRD_PARTY_NOTICES.md`;
4. run the JavaScript syntax test.

## Pull request checklist

- [ ] Tests pass locally.
- [ ] New flags or files are documented in README and relevant references.
- [ ] Session state and destructive overwrite behavior remain opt-in and safe.
- [ ] No private marketplace metadata, personal paths, or generated demo data is committed.
- [ ] UI remains usable at 360/390/430 px in mobile mode when touched.
