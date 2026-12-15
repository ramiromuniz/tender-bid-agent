# CLAUDE.md — Tender Bid Agent

Read this whole file at the start of every session. It is the handover from the planning chat.

## Who I am and why this project exists

I'm Ramiro, a data scientist (2 years, insurance) moving into AI Engineer / Forward Deployed Engineer roles in 2027.
This project has two jobs, in this order:

1. **Teach me.** I need to understand every concept and every decision well enough to defend it in an interview,
   especially system design interviews. Learning matters more than speed.
2. **Impress employers.** A public portfolio project that shows a useful agent built the way agents should be built:
   evals, tests, CI/CD, cloud deployment, observability, guardrails, clear decisions.

I don't need to type every line myself. You can write the code. But I must understand it.

## How to work with me (tutor mode)

- **Explain in plain English, always with a concrete real-world example.** No jargon without a translation.
  Example of the style I want: "A workflow is a recipe with fixed steps. An agent is a chef handed a fridge and told to make dinner."
- **Before each milestone:** explain the concepts it covers in 5 minutes max, with a real-world example, then build.
- **When there's a real design choice:** give me 2–3 options with trade-offs in plain words and let me choose.
  Record the choice in `DECISIONS.md`.
- **After each milestone:** ask me 3 interview-style questions about what we built (at least one system design question,
  one "why did we do X and not Y"). Don't give the answer until I've tried. Log them in `docs/learning-log.md`.
- I ask lots of small questions and open-ended "what do you think" questions. Take them seriously; there's often no right answer.
- Keep changes small and explain what each file does the first time it appears.
- If I'm about to do something that's bad practice, say so directly.

## The project

**Problem:** Insurers bid for UK public-sector insurance tenders (e.g. a council's motor fleet or liability cover, split into lots).
Finding relevant tenders, checking them against risk appetite and company policy, and drafting the submission takes days of manual work.

**What the system does:** acting for a **fictional insurer**:

1. Finds new insurance tenders on Find a Tender (UK central procurement platform, public OCDS API; insurance CPV codes 66510000 and 66000000).
2. Reads the tender documents and extracts structured fields.
3. Checks each lot against the insurer's risk appetite and policies: **hard rules in code**, plus LLM judgement that **cites its sources**.
4. Decides **bid / no-bid / refer to underwriter**, with reasons.
5. Drafts answers to the tender's quality questions.
6. An **underwriter reviews, adds the price, and approves**. Output is a submission pack, never an automatic submission.

**Data reality:** notices are public via the API, but full tender packs usually sit on e-tendering portals behind registration.
So we use real notices + realistic tender packs we write ourselves (this also gives us a controlled eval set).

## Design principles (interview talking points)

- Anything that must be right every time goes in **code** (rules engine). The LLM interprets and writes.
- Use an **agent only where the path can't be decided in advance**. Everything else is a plain workflow.
- **Every LLM output has a schema** (Pydantic / structured outputs). Every claim cites a source document.
- **Measure everything with evals.** Build the golden dataset alongside the features, not at the end.
- **A human signs off anything that commits money.** The agent never prices a bid.
- Tender documents are **untrusted input** (indirect prompt injection risk).
- Track **cost and latency per tender** from the start.

## Hard rules

- **No Zurich data, prompts, rules or documents. Ever.** The insurer is fictional; we write its appetite and policy docs ourselves.
  Pick a name that is clearly not a real insurer (check before using it).
- **Never commit secrets.** `.env` is git-ignored; secrets live in Azure Key Vault; GitHub signs in to Azure via OIDC (no stored keys).
- **Azure costs:** set a budget alert before creating paid resources; use free/cheapest tiers; tell me before creating anything that costs money and roughly what it costs.

## Stack

- Python 3.12, `uv`, `ruff`, `mypy`, `pytest`, `pre-commit`
- Pydantic, FastAPI, Docker
- LangGraph (main orchestration, human-in-the-loop), CrewAI (drafting step, only as a measured comparison vs a single agent), MCP (insurer knowledge base as an MCP server), promptfoo (red-teaming)
- **Azure only:** Azure OpenAI (AI Foundry), Document Intelligence, AI Search (hybrid + semantic ranker), Functions (scheduled ingestion),
  Container Apps + Container Registry, Blob Storage, Postgres Flexible Server or Cosmos DB, Key Vault, managed identity, Entra ID,
  Application Insights (OpenTelemetry), Bicep for infrastructure as code
- GitHub Actions for CI/CD

## Engineering workflow

- `main` is protected. Every change goes on a short-lived branch (`feat/...`, `fix/...`, `chore/...`) and merges via pull request (squash merge).
- Conventional commit messages (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `ci:`). Commit as we go; employers read history.
- CI on every PR: lint (ruff), type check (mypy), tests (pytest), later Docker build and an **eval gate** that fails if quality drops.
- CD: merge to `main` → deploy to staging; manual approval → production. Tag releases.
- `DECISIONS.md`: one short entry per real decision (context, options, choice, why).
- Tests for the rules engine are non-negotiable. LLM calls are mocked in unit tests.

## Milestones (no deadlines; I build when I can)

- [x] **M0 Foundations:** repo structure, uv, ruff, mypy, pytest, pre-commit, GitHub Actions CI, PR template, branch protection, README skeleton, DECISIONS.md, docs/learning-log.md
- [x] **M1 Ingestion:** Find a Tender client (check the current API docs first, don't guess endpoints), filter insurance tenders, Pydantic models for notices and lots, save raw JSON, tests using recorded fixtures (no live API calls in CI)
- [x] **M2 Azure foundations:** budget alert, resource group, Bicep, Key Vault, Storage, managed identity, GitHub OIDC; ingestion running as a timer-triggered Azure Function
- [ ] **M3 Knowledge + rules + extraction:** fictional insurer's appetite and policy docs, YAML rules engine (bid / no-bid / refer), field extraction with Document Intelligence + Azure OpenAI structured outputs; start the golden dataset
- [ ] **M4 Evals:** golden set (I label tenders myself), per-field extraction metrics, decision accuracy, eval gate in CI
- [ ] **M5 Retrieval:** AI Search hybrid search over insurer docs, citations, retrieval metrics (Recall@k, MRR), insurer knowledge base exposed as an MCP server
- [ ] **M6 Agent + API:** LangGraph triage agent with underwriter approval step, FastAPI, Docker, Container Apps, staging/prod CD
- [ ] **M7 Drafting:** single-agent drafter vs CrewAI crew (writer, compliance checker, reviewer), compared with an LLM judge calibrated against my own scores
- [ ] **M8 Production hardening:** promptfoo red-team (prompt injection via tender docs), tracing + dashboards in App Insights, cost per tender, caching, model routing (cheap model first)
- [ ] **M9 Present:** README with metrics up front and architecture diagram, `docs/system-design.md`, 3-minute demo video

## Current status

- **2026-12-13:** M0 done (PR #1). uv + Python 3.12, src layout, ruff, strict mypy, pytest, pre-commit (incl. gitleaks),
  GitHub Actions CI (`checks` job), PR template, DECISIONS.md (D001–D006), learning log. Repo is **public**.
  `main` protected by ruleset `protect-main` (PR required, squash only, `checks` must pass and be up to date, no bypass).
- **2026-12-13:** M1 done (PR #3). `src/tender_bid_agent/ingestion/`: Pydantic OCDS models, CPV insurance filter
  (`6651*` or `66000000`, D007), httpx client (links.next pagination, Retry-After backoff, same-host check), local raw store +
  watermark (D009: overlap 5 min, at-least-once, idempotent), CLI `python -m tender_bid_agent.ingestion`. 46 tests on recorded
  fixtures (OGL, `parties` stripped). Verified live: Belfast City Council tender (liability + motor fleet lots) saved.
  API facts (checked 2026-12-13): no API key, no CPV filter server-side, lot CPVs live on `tender.items[].relatedLot`, `documents` usually empty.
- **2026-12-15:** M2 in progress. Done: Azure free trial (own tenant, $200, ends ~2027-01-12), resource group
  `rg-tenderbid-dev-uks` (UK South), Azure CLI + Bicep installed. Ramiro declined a budget alert (monitors manually; Log Analytics
  capped at 1 GB/day instead). PR #5: quarantine, forward-only watermark, Blob stores. `infra/main.bicep` deployed (portal custom
  template): Flex Function App `func-tenderbid-dev-uks`, storage `sttenderbiddevuks` (shared keys off; containers raw/quarantine/state/app-package),
  App Insights, Key Vault (empty, RBAC), GitHub OIDC identity `id-tenderbid-github` (main branch only, Website Contributor on the Function App).
  Timer function `functionapp/function_app.py` + `deploy.yml` workflow (needs repo variables AZURE_CLIENT_ID/TENANT_ID/SUBSCRIPTION_ID).
- **2026-12-15:** M2 done. Deploy workflow green after two fixes: repo variables AZURE_CLIENT_ID/TENANT_ID/SUBSCRIPTION_ID set;
  OIDC subject is now GitHub's ID-based format `repo:ramiromuniz@73760479/tender-bid-agent@1494894064:ref:refs/heads/main` (PR #7).
  First hourly run 20:00 UTC: 34 notices checked, Belfast tender saved to `raw/releases/`. Infra deploys: `az deployment group create`
  from a local checkout (not from CI yet). Flex has no portal code editor; the deployed zip is in the `app-package` container.
- **Next:** M3 Knowledge + rules + extraction. Brief the concepts first, then choices (insurer name, rules format). Quote Azure OpenAI
  and Document Intelligence costs before creating them. Budget alert still declined; re-raise once before trial ends (~2027-01-12).
  Later (M8): quarantine-count metric + alert, circuit breaker on high invalid rate. Consider a Bicep build check in CI.
- **Notes for future sessions:** Windows dev machine. PowerShell 5.1 adds a BOM when writing UTF-8, which breaks TOML: write files with the Write tool or Python, not `Set-Content`.
  Third-party GitHub Actions are pinned to commit SHAs (setup-uv has no floating major tag).
  Interview questions: focus on AI/system design, not git mechanics (Ramiro's preference).
  After Ramiro says a PR is merged, verify with `gh pr view` before branching from `main`.

- **IMPORTANT:** I need you to not be verobse in your answers. I want to read the code and understand it, not read a long explanation. If you need to explain something, do it in a few sentences with a concrete example. Make sure the concept is clear and the example is relevant. If you can't explain it in a few sentences, break it down into smaller parts. No analogies
