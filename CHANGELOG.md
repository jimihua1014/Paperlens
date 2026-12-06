# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- `--no-cache` now really disables the cache. Previously `Cache` read
  `cache_dir=None` as "use the default directory", so a stale batch could be
  replayed even when the user explicitly asked for fresh annotations.
- An empty model answer (`{"paragraphs": []}`) is no longer written to the
  cache. One malformed response used to poison the cache permanently, and every
  later run produced a report with no highlights and no visible cause. The
  cache key also moved to `v2`, so affected entries are ignored.
- Added regression tests for both behaviours (`tests/test_cache.py`).

## [0.1.0] — 2026-12-05

First public release. The pipeline runs end to end: paper in, single-file HTML
close-reading report out.

### Added

- `paperlens build` — annotate a `.pdf` / `.md` / `.txt` paper into a
  self-contained bilingual report.
- `paperlens demo` — render the bundled 10-paragraph fixture offline, no API
  key required (also available as `build --demo`).
- `paperlens check` — structural self-check for a generated report
  (placeholder leakage, missing `.paper-grid`, unbalanced tags).
- Five-colour argument dimensions: thesis, term, evidence, concession, method —
  each with a clickable legend chip that mutes its highlights.
- Per-paragraph annotation cards: paragraph function (12-value whitelist),
  logical role, argumentative move(s) / potential weak point, and a one-line
  verdict; the card's accent colour is derived from the paragraph function.
- Bottom argument outline: five-stage skeleton (question → thesis → evidence →
  rebuttal → conclusion), one-sentence thesis, strongest link, weakest link.
- Three-pass span location (exact → NFKC-normalised with an index map →
  truncated word sequence) so highlights never drift.
- Overlap resolution that guarantees non-nesting `<mark>` elements.
- Content-hash annotation cache (`~/.cache/paperlens`), `--no-cache` to bypass.
- Providers: DeepSeek, OpenAI, Moonshot, Zhipu, Ollama, LM Studio, plus any
  OpenAI-compatible `--base-url`.
- `audit()` content check: reports empty highlights, low locate rates, missing
  translations, and a missing outline without failing the build.
- Responsive layout (single column under 1080px), print stylesheet, keyboard
  navigation (`J` / `K`), paragraph ↔ annotation hover linking.
- Zero runtime dependencies; PyMuPDF only as the optional `paperlens[pdf]`
  extra.
- unittest suite (66 tests, offline) and a GitHub Actions matrix over
  Python 3.9 / 3.12 on Ubuntu and Windows, including a wheel-content check.

### Known limitations

- Two-column PDFs with heavy floats may lose reading order; convert to text.
- Annotation quality tracks the model; small local models miss concessive moves.
- English → Chinese only for now.
