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
