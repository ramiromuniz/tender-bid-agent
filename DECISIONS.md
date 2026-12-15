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
- **Update:** the validation gap is closed by D013 (quarantine).

## D010: Stay on GitHub Actions for CI/CD, not Azure DevOps Pipelines (2026-12-13)

- **Context:** Ramiro knows Azure DevOps from work; CI already runs on GitHub Actions.
- **Options:** A) GitHub Actions; B) code on GitHub, pipelines in Azure DevOps; C) move repo + pipelines to Azure DevOps.
- **Choice:** A.
- **Why:** Code, PRs and CI results in one public place; free for public repos; already working. B adds a second system and
  a GitHub↔Azure DevOps connection to secure; C loses the public portfolio. Concepts map 1:1 (pipeline/job/task ≈ workflow/job/action).

## D011: GitHub signs in to Azure as a user-assigned managed identity with a federated credential (2026-12-13)

- **Context:** The deploy workflow needs Azure access without a stored secret (OIDC).
- **Options:** A) user-assigned managed identity + federated credential; B) Entra app registration (service principal) + federated credential.
- **Choice:** A.
- **Why:** Lives in the resource group and is declared in Bicep with everything else; no app registration to manage.
  Trust is scoped to `repo:ramiromuniz/tender-bid-agent` on `main`. B is the classic enterprise pattern, but sits outside the resource group.

## D012: Create Key Vault now, empty, with RBAC access (2026-12-13)

- **Context:** With managed identity and OIDC there are currently no secrets to store.
- **Options:** A) create it now; B) wait for the first real secret.
- **Choice:** A.
- **Why:** Costs ~$0 when unused, so the pattern (RBAC, managed identity access) is ready when a secret appears.
  Principle stays: avoid secrets first (managed identity), store them in Key Vault only if they must exist.

## D013: Quarantine invalid notices; watermark only moves forward (2026-12-13)

- **Context:** Skipping invalid notices meant silent data loss (the watermark moves past them). Overlapping runs could move the watermark back.
- **Choice:** Save failed notices with their validation errors to `quarantine/` and count them. After a successful run, write the
  watermark only if it is later than the stored one.
- **Why:** Nothing is dropped silently; quarantined notices can be inspected and re-processed after a model fix.
  A slow run finishing late can't pull the watermark back. Alerts on quarantine counts come later with monitoring.

## D014: Hourly ingestion on Functions Flex Consumption; package built on the GitHub runner (2026-12-15)

- **Context:** Ingestion must run hourly without a laptop, cheaply, with no stored secrets.
- **Choice:** Flex Consumption plan (512 MB, max 1 instance), Python 3.12, timer `0 0 * * * *` (UTC). The deploy workflow
  builds the package on `ubuntu-latest` (locked deps from `uv.lock` + our package into `.python_packages`) and uploads it
  with `Azure/functions-action` after OIDC sign-in. No remote build.
- **Why:** Flex is Microsoft's current serverless plan; 720 runs/month sit far inside the 250k executions / 100k GB-s free grant.
  Building on the runner installs exactly the versions in `uv.lock` (remote build would re-resolve `requirements.txt`).
  The timer takes a blob lock in host storage, so runs never overlap; idempotent saves make any repeat harmless.
- **Infra:** `infra/main.bicep`; first deployed from the portal (custom template), later via `az deployment group create`.
