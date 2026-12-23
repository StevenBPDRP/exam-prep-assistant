# Changelog

All notable changes are documented here. The project follows semantic versioning.

## [2.1.0] - GitHub distribution release

### Changed

- Unpacked the binary `assets/app-template.zip` into an auditable `template/` tree.
- Refactored `SKILL.md` into a concise progressive-disclosure skill entrypoint.
- Added English and Simplified Chinese READMEs, architecture diagram, examples,
  contribution and security policies, license files, issue templates, and CI.
- Removed platform-marketplace metadata and the platform-sourced icon; generated a
  new flat repository icon.
- Standardized shared helpers in `scripts/common.py`.
- Raised the documented minimum Python version to 3.9.

### Fixed

- Fixed logo-based icon generation so `.icns` and `.ico` files are produced.
- Prevented silent deletion of existing desktop apps and package outputs without
  `--force`.
- Preserved existing project data and extra files when re-scaffolding with `--force`.
- Made `doctor.py` use `--no-runtime-file` and stop deleting an existing runtime file.
- Made `build_bank.py` handle comma/semicolon-separated string tags correctly and
  switched stem deduplication from MD5 to SHA-256.
- Prevented same-stem PDF page renders from overwriting one another during ingest.
- Added body-size limits, a request timeout, host-aware port probing, CSP, security
  headers, Markdown HTML sanitization, and safe URL filtering.
- Scoped macOS ATS to localhost instead of allowing arbitrary loads.
- Made closing the native macOS window terminate the bundled server process.

## [2.0.1] - 2026-12

- Marketplace metadata and keyword optimization release; runtime unchanged.

## [2.0.0] - 2026-12

- Added marketing-facing skill metadata and expanded delivery documentation.

## [1.3.0] - 2026-12

- Added macOS native WKWebView packaging with PyInstaller.

## [1.2.0] - 2026-12

- Added platform metadata, safer content handling, and parsing fixes.

## [1.1.0] - 2026-12

- Added mobile layout and LAN mode.

## [1.0.0] - 2026-12

- Initial local-first exam-practice generator.
