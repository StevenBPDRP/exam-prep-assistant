# Data model and HTTP interface

## Question JSON (`qa.json`)

`build_bank.py` accepts a JSON array, `{ "questions": [...] }`, or JSONL.

| Field | Required | Notes |
|---|---|---|
| `stem` / `question` | yes | At least 4 characters; `stem` takes precedence |
| `options` / `choices` | yes | At least 2. Supports `[{"key":"A","text":"..."}]`, `{"A":"..."}` or plain strings with optional `A.` prefixes |
| `answer` / `answers` | yes | `["B"]`, `"B"`, or `"AB"`; unknown keys are ignored |
| `type` | no | `single` / `multiple`; inferred from answer count when omitted |
| `explanation` / `analysis` | no | Answer explanation |
| `tags` | no | Array, or a comma/Chinese-comma/semicolon separated string |
| `source` / `source_pages` | no | Source label and page numbers |
| `number` | no | Original question number; falls back to input order |
| `needs_review` | no | Mark uncertain extraction; counted in bank metadata |

Output: `<project>/data/bank/questions.json`

```json
{
  "meta": {
    "title": "Local question bank",
    "source": "input files",
    "total": 1,
    "needs_review": 0,
    "missing_numbers": [],
    "built_at": "2026-01-01T00:00:00+00:00"
  },
  "questions": [
    {
      "id": "q0001",
      "number": 1,
      "type": "single",
      "stem": "...",
      "options": [{"key": "A", "text": "..."}],
      "answer": ["A"],
      "explanation": "...",
      "tags": ["general"],
      "primary_tag": "general",
      "tag_scores": {"general": 1.0}
    }
  ]
}
```

Deduplication normalizes the stem and uses a SHA-256 digest. Duplicate entries
are skipped and listed in the command output.

## `topics.json`

Path: `<project>/data/topics.json`

```json
{
  "version": 1,
  "topics": {
    "security": {
      "label": "Security",
      "summary": "",
      "focus": "",
      "action": "",
      "keywords": {"loopback": 2},
      "refs": []
    }
  }
}
```

- Keywords score question stems and options for automatic tagging.
- Tags seen in `qa.json` that are absent from `topics.json` are added automatically.
- `focus`, `action`, and `refs` make weak-topic explanations more useful.

## Notes layout

```text
content/
├── _meta.json                  # optional: {"name": "...", "default_group": "..."}
├── source-a/
│   ├── _meta.json              # optional: display name, group mapping
│   ├── 01-chapter.md
│   └── 02-chapter.md
└── loose-note.md
```

`build_notes.py` writes `content/index.json`. Each document records `id`,
`title`, `file`, `headings` (with anchors), `group`, and `order`.

## Runtime state

| File | Purpose |
|---|---|
| `data/study.db` | SQLite state created when the server starts: attempts, wrong book, favorites, weaknesses, meta |
| `data/bank/questions.json` | Built question bank |
| `data/topics.json` | Topic metadata |
| `content/index.json` | Built note index |
| `data/runtime.json` | Port, PID, start time for the standard launcher |
| `data/server.log`, `data/server.out.log` | Service and launcher logs |

Do not ship `data/study.db` as a prebuilt file; it is local user state.

## HTTP interface

The server binds to `127.0.0.1` by default. `--lan` (or `config.json` host
`0.0.0.0`) exposes the same unauthenticated API to the local network.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/status` | App identity and counts |
| GET | `/api/topics` | Topic list |
| GET | `/api/catalog` | Filterable question catalog |
| GET | `/api/dashboard` | Progress summary |
| GET | `/api/questions/<id>` | Question detail |
| GET | `/api/questions/<id>/source-info` | Source page metadata |
| GET | `/api/questions/<id>/source?index=N` | Cached page screenshot |
| POST | `/api/questions/<id>/answer` | Submit `{"selected":["B"]}` |
| POST | `/api/favorites/<id>` | Toggle favorite |
| GET | `/api/wrong?status=active` | Wrong-answer book |
| POST | `/api/wrong/<id>/status` | Set `active` or `resolved` |
| GET/POST | `/api/weaknesses`, `/api/weaknesses/analyze` | Weakness list and analysis |
| GET/POST | `/api/weaknesses/<n>`, `/api/weaknesses/<n>/status` | Weakness detail/status |
| GET | `/api/knowledge` | Note catalog |
| GET | `/api/knowledge/doc?doc_id=<id>` | Note Markdown |
| POST | `/api/knowledge/sync` | Disabled in local mode |
| POST | `/api/reload` | Reload bank/topics/notes |

`start.py` verifies `/api/status` `app_id` before opening a port, so another local
app cannot be mistaken for this one. Static responses include a restrictive CSP,
`X-Frame-Options: DENY`, and `nosniff`.
