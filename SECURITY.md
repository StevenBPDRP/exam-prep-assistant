# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 2.1.x | Yes |
| 2.0.x and earlier | No |

## Reporting a vulnerability

Please report security issues privately through GitHub's **Security → Report a
vulnerability** flow for this repository. Do not include real study material,
personal data, API keys, or database files in a public issue.

Include the affected version, reproduction steps, impact, and any suggested fix.
You can expect an acknowledgement and a disposition after triage.

## Threat model and boundaries

Exam Prep Assistant is a **single-user local application generator**, not a
multi-tenant service.

### Default mode

- The HTTP server binds to `127.0.0.1`.
- The app has no login because the loopback interface is the trust boundary.
- Study state is stored locally in `data/study.db`.
- Build scripts do not upload files or send telemetry.
- The optional OpenAI-compatible AI hook in `config.json` is disabled by default;
  enabling it sends the configured weak-topic summary only to the configured URL.

### LAN mode (`--lan`)

`--lan` sets the service host to `0.0.0.0`. The API is **unauthenticated**, has no
user separation, and can read the question bank and notes or change study state
for anyone who can reach the port. Use it only on a trusted private network.
Never port-forward it, expose it through a tunnel, or treat it as an internet
service.

### Content and browser processing

- Question stems and explanations are rendered as escaped plain text.
- Markdown notes allow a limited HTML surface; a client-side sanitizer strips
  scripts, frames, forms, event-handler attributes, and unsafe URL schemes.
- Responses include a restrictive Content Security Policy, `X-Frame-Options:
  DENY`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
- Request bodies larger than 1 MB are rejected.
- Static file delivery rejects path traversal.
- Imported source material is still untrusted input. Review scripts and content
  before sharing an app with other people.

### Generated artifacts

- Re-scaffolding a non-empty directory requires `--force` and preserves `data/`.
- Replacing desktop apps or package outputs requires `--force`.
- Native macOS bundles use ad-hoc signing by default. Treat a downloaded bundle
  as untrusted until you verify its provenance and signature.
