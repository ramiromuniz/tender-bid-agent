# Tender Bid Agent

> Finds UK public-sector insurance tenders, checks each lot against a fictional insurer's risk appetite,
> recommends **bid / no-bid / refer**, and drafts the quality answers. An underwriter prices and approves.
> The agent never submits and never prices.

![CI](https://github.com/ramiromuniz/tender-bid-agent/actions/workflows/ci.yml/badge.svg)

**Status:** early development (M0 Foundations). Metrics, architecture diagram and demo will live here.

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

## Project docs

- [DECISIONS.md](DECISIONS.md): design decisions and why
- [docs/learning-log.md](docs/learning-log.md): interview-style questions per milestone
