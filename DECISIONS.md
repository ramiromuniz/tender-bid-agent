# Decisions

One short entry per real decision: context, options, choice, why. Newest at the bottom.

---

## D001: uv for Python and dependency management (2026-12-13)

- **Context:** Need reproducible environments on laptop, CI and Azure containers.
- **Options:** pip + venv + requirements.txt; Poetry; uv.
- **Choice:** uv.
- **Why:** One tool installs Python itself, resolves dependencies and writes a cross-platform lock file (`uv.lock`).
  Much faster than pip/Poetry, which keeps CI quick. Lock file guarantees CI runs exactly what ran locally.

## D002: src layout (2026-12-13)

- **Context:** Where the package code lives.
- **Options:** Flat (`tender_bid_agent/` at repo root); src (`src/tender_bid_agent/`).
- **Choice:** src layout.
- **Why:** Tests must import the *installed* package, not whatever happens to be in the working directory.
  Catches packaging mistakes locally instead of in Docker. Cost: one extra folder level.

## D003: mypy in strict mode from day one (2026-12-13)

- **Context:** The design relies on typed schemas (Pydantic) flowing between steps.
- **Options:** Default mypy; strict mypy; no type checking.
- **Choice:** Strict.
- **Why:** Cheap to adopt on an empty codebase, very expensive to retrofit. Forces `None` handling and typed function signatures.

## D004: pre-commit runs ruff and mypy from the project environment (2026-12-13)

- **Context:** pre-commit normally installs its own copy of each tool, which can drift from the version CI uses.
- **Options:** Official ruff/mypy pre-commit mirrors; local hooks calling `uv run`.
- **Choice:** Local hooks via `uv run`.
- **Why:** One source of truth for tool versions (`uv.lock`), so local and CI results always agree. mypy also sees
  the project's real dependencies (the isolated mirror would not). Generic hygiene and gitleaks secret scanning use standard hooks.

## D005: Public repository from day one (2026-12-13)

- **Context:** Branch protection is not enforced on private repos on GitHub Free.
- **Options:** Public now; private until polished (protection unenforced).
- **Choice:** Public now.
- **Why:** Enforced branch protection, unlimited Actions minutes, and the full commit history is part of the portfolio.
  Requires discipline: no secrets (gitleaks + `.gitignore`), no real insurer data.

## D006: LF line endings for all text files (2026-12-13)

- **Context:** Developing on Windows (CRLF) while CI and containers run Linux (LF).
- **Choice:** `.gitattributes` with `* text=auto eol=lf`.
- **Why:** Avoids whole-file diffs and hook failures caused purely by line-ending differences.

## D007: Insurance filter = any CPV starting `6651`, or exactly `66000000` (2026-12-13)

- **Context:** The Find a Tender API has no server-side CPV filter, so we filter client-side. Per-lot CPV codes sit on
  `tender.items[]` (linked by `relatedLot`), not on the lot. `66000000` is the parent of *all* financial services (banking too).
- **Options:** A) exact match on 66510000/66000000; B) prefix `6651` on tender + item codes, plus exact 66000000; C) prefix `66`.
- **Choice:** B.
- **Why:** A misses tenders tagged only with child codes (e.g. 66514110 motor). C lets in banking, pensions, treasury
  (seen live: 66110000 payment services, 66171000 accounting advice). B catches all insurance codes; a tender tagged
  only `66000000` may still be non-insurance, and the triage step can reject it later.

## D008: Sync `httpx` client; tests use hand-picked recorded fixtures with `httpx.MockTransport` (2026-12-13)

- **Context:** Need an HTTP client and tests that never call the live API in CI.
- **Options:** client: `requests`, sync `httpx`, async `httpx`. Tests: hand-picked fixtures + MockTransport, or VCR cassettes.
- **Choice:** sync `httpx` + hand-picked fixtures.
- **Why:** A few requests per run, so async adds complexity for no gain. `httpx` is typed and has a built-in mock transport.
  Hand-picked fixtures make each test's scenario explicit (multi-lot, no lot value, banking near-miss); cassettes are
  large, opaque and can silently change when re-recorded. Fixtures have `parties` removed: the repo is public and it holds personal contact details.

## D009: Incremental ingestion: watermark + overlap, at-least-once, raw-first, insurance-only storage (2026-12-13)

- **Context:** Ingestion runs on a schedule (Azure Function in M2) and must not miss or duplicate notices.
- **Choice:** Query `updatedFrom = last watermark − 5 min`. Advance the watermark only after the whole window succeeds.
  Save each matching release's raw JSON keyed by release id (overwrite = idempotent). Store only insurance matches.
- **Why:** A crash repeats the window instead of losing it (at-least-once); idempotent saves make repeats and the overlap
  harmless. Raw-first lets better parsers re-process old data without re-calling the API. Non-insurance notices are
  ~98% of volume and can be re-fetched from the API if the filter changes, so storing them isn't worth it.
- **Known gap:** a release that fails validation is logged and skipped; it isn't quarantined. Revisit if this happens in practice.
