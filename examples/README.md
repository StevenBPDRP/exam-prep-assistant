# Examples

- `questions.json` — six original demo questions covering architecture, ingestion, security, and workflow.
- `notes/` — Markdown notes plus `_meta.json` for grouping.
- `materials/` — a small Markdown file for testing the ingestion stage.
- `build_demo.py` — builds a complete demo app in one command:

```bash
python3 examples/build_demo.py --dest .demo/exam-prep
```

The generated demo is intentionally ignored by Git. Run `python3 .demo/exam-prep/start.py` to open it locally.
