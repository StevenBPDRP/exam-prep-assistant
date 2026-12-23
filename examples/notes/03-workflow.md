# Content workflow

## 1. Scaffold

Create the standalone project with `scripts/scaffold.py`.

## 2. Ingest

Run `scripts/ingest.py` to normalize PDF, DOCX, Markdown, or TXT material into Markdown.

## 3. Structure

An AI agent (or a person) converts practice material into `qa.json` and copies explanatory material into `content/`.

## 4. Build and verify

Run `build_bank.py`, `build_notes.py`, and `doctor.py`. The generated project then runs without the skill repository or an AI client.
