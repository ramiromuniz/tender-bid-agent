# Tender Bid Agent

> Finds UK public-sector insurance tenders, checks each lot against a fictional insurer's risk appetite,
> recommends **bid / no-bid / refer**, and drafts the quality answers. An underwriter prices and approves.
> The agent never submits and never prices.

![CI](https://github.com/ramiromuniz/tender-bid-agent/actions/workflows/ci.yml/badge.svg)

**Status:** early development (M1 Ingestion). Metrics, architecture diagram and demo will live here.

## Why

Insurers bid for public-sector tenders (e.g. a council's motor fleet or liability cover, split into lots).
Finding relevant tenders, checking them against appetite and policy, and drafting a submission takes days of manual work.

## How it works (planned)

1. **Ingest** new insurance notices from the Find a Tender OCDS API (CPV 66000000 / 66510000).
2. **Extract** structured fields from tender documents.
3. **Check** each lot: hard rules in code, plus LLM judgement that cites its sources.
4. **Decide** bid / no-bid / refer to underwriter, with reasons.
5. **Draft** answers to quality questions.
6. **Underwriter** reviews, adds the price, approves → submission pack.

The insurer is fictional. Its appetite and policy documents are written for this project.

## Local development

Requires [uv](https://docs.astral.sh/uv/).

```bash
uv sync                          # install Python 3.12 + all dependencies from uv.lock
uv run pre-commit install        # run checks on every commit
uv run pytest                    # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

## Run ingestion

Fetches tender notices from the [Find a Tender](https://www.find-tender.service.gov.uk/) OCDS API, keeps insurance
ones (CPV `6651xxxx` or `66000000`), and saves their raw JSON to `data/raw/releases/`. The next run continues from the
saved watermark in `data/state/watermark.json`. Notices that fail validation go to
`data/quarantine/` with the errors, instead of being dropped.

```bash
uv run python -m tender_bid_agent.ingestion                       # since last run (first run: last 7 days)
uv run python -m tender_bid_agent.ingestion --since 2026-12-01    # backfill from a date
```

Notice data: Open Government Licence v3.0.

## Run in Azure

`infra/main.bicep` creates a Function App (Flex Consumption, Python 3.12), storage (no account keys), App Insights,
Key Vault and a GitHub OIDC identity. `functionapp/function_app.py` runs ingestion every hour on the hour (UTC),
saving to Blob Storage (`raw/`, `quarantine/`, `state/`). Every merge to `main` deploys via `.github/workflows/deploy.yml`.

```bash
az deployment group what-if -g rg-tenderbid-dev-uks -f infra/main.bicep -p dataReaderPrincipalId=<your object id>
az deployment group create  -g rg-tenderbid-dev-uks -f infra/main.bicep -p dataReaderPrincipalId=<your object id>
```

## Project docs

- [DECISIONS.md](DECISIONS.md): design decisions and why
- [docs/learning-log.md](docs/learning-log.md): interview-style questions per milestone
