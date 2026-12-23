# Local-first architecture

The generated application has three main layers:

1. **Content layer** — `data/bank/questions.json`, `content/`, and source extraction records.
2. **Local service** — a standard-library HTTP server that reads the content and stores study state in `data/study.db`.
3. **Interface** — a static single-page app served from `web/`.

## Why local first

The default server binds to `127.0.0.1`. No account, telemetry endpoint, or external API is required.

## Rebuilding content

Deterministic tools are copied into `tools/` inside the generated project, so the app can be rebuilt after it leaves this repository.
