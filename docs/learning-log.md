# Learning log

Interview-style questions after each milestone. My answer first, then the feedback.

---

## M0 Foundations

Merged in PR #1 (2026-12-13).

**Q1 (system design).** pre-commit and CI run the same checks. Is that duplication? Where should a slow, paid LLM eval gate run?
- *My answer:* catching errors early at each stage is cheaper than letting them through to an expensive 5-minute model run; guardrails at each step are the responsible way to work.
- *Feedback:* Right core idea (shift left: cheapest place to catch a bug). Missing piece: the layers aren't duplicates. pre-commit is **fast but skippable**, CI is **slower but enforced**. Eval gate: not on every commit; run in CI only on PRs touching prompts/models/extraction, plus nightly on `main`.

**Q2 (why X not Y).** Why pin `setup-uv` to a commit SHA, and why commit `uv.lock`?
- *My answer:* didn't know.
- *Feedback:* Same idea: **reproducibility, pin exactly what you run.** Without a lock file, a dependency's new release can break CI on unchanged code. A movable tag can be pointed at malicious code (2025 tj-actions supply-chain attack); a SHA can't change.

**Q3 (why X not Y).** What does "require branches to be up to date before merging" prevent?
- *My answer:* didn't know.
- *Feedback:* Two PRs each pass CI against the old `main` (A renames a function, B calls the old name); merged together, `main` breaks. The setting forces a re-test against the latest `main`. Cost: re-runs and waiting; big teams use a merge queue.

**Takeaway:** prefer questions on AI/system design over git mechanics going forward.

---

## M1 Ingestion

Merged in PR #3 (2026-12-13).

**Q1 (system design).** Hourly Azure Function; a slow run overlaps the next one. With watermark + overlap + overwrite-on-save, what goes wrong?
- *My answer:* asked for the explanation.
- *Explanation:* Both runs fetch overlapping notices and save them twice. That's harmless, because saves are idempotent (same id → same file, atomic rename).
  The watermark can move **backwards** if the slower, earlier run finishes last (10:00 → 09:00), so the next run re-reads an extra hour. Result: wasted
  work, no data loss. Guards: only move the watermark forward (`max(current, new)`); prevent overlap with a lock (Functions timer triggers run as a singleton by default).
  Line: *make concurrency harmless first (idempotency), then unlikely (locking); don't rely on the lock alone.*

**Q2 (why X not Y).** Why filter insurance tenders with CPV codes in code, not an LLM?
- *My answer:* If deterministic code can solve it, that comes first; LLMs are for reasoning. With fixed codes an LLM is unnecessary, unauditable and expensive.
  An LLM would make sense if we only had the documents and had to decide whether it's insurance.
- *Feedback:* Strong. Addition: the hybrid middle case. Code narrows (cheap, auditable), and the LLM judges only the ambiguous remainder (e.g. tenders tagged
  only `66000000`, which may be banking). That's the pattern for the whole project (M3 triage).

**Q3 (production).** Invalid notices are logged and skipped. What's the risk?
- *My answer:* invalid data could crash downstream processing across our APIs and agents.
- *Feedback:* Half right. Validation does protect downstream, but because we *skip*, the real risk is **silent data loss**: the watermark moves past
  a skipped notice and it's never seen again. With schema drift (the API renames a field), every notice fails and runs "succeed" with 0 saved for weeks.
  Fixes: quarantine (dead-letter) raw failures for re-processing; metric + alert on invalid count / zero-saved streaks; circuit breaker that fails the
  run (watermark doesn't move) if the invalid rate is above a threshold.

---

## M2 Azure foundations (general AI engineering questions)

Deployed 2026-12-15 (PRs #5, #6, #7). First hourly run at 20:00 UTC: 34 notices checked, 1 insurance tender saved.

**Q1 (system design).** 10,000 PDF contracts/day; an LLM extracts 15 fields into a database. Failures, duplicates, cost?
- *My answer:* SHA-256 duplicate check before the LLM; OCR → LLM structured output → Pydantic validation; LLM-as-judge against the
  source; write to the DB schema. Retry with backoff, after 3 failures send to a human with the file and reason. Observability to trace
  cost per step; cheaper models for easy jobs, stronger ones for orchestration.
- *Feedback:* Strong. Add: queues between stages (absorb bursts, no lost work, dead-letter queue for failures); the hash as an
  idempotency key in the DB (upsert by hash, so retries never duplicate rows); on validation failure, re-prompt once with the errors before
  escalating; batch API (~half price, async) for non-urgent work; run the judge on a sample, not every document.

**Q2 (why X not Y).** Serverless function, container or VM for: (a) nightly ticket summary, (b) real-time chat API on a hosted LLM,
(c) your own open-source model on a GPU?
- *My answer:* didn't know.
- *Answer:* (a) serverless: short, scheduled, idle most of the day, pay per run. (b) container: always warm (no cold starts), streaming,
  long requests, scales by adding copies. (c) VM (or a managed GPU endpoint): needs GPU drivers, model held in memory, full machine control.
  Line: *serverless for short/bursty/scheduled work, containers for always-on services, VMs when you need the hardware or OS.*

**Q3 (AI quality).** How do you know an LLM claim classifier is good enough to ship, and notice if it gets worse?
- *My answer:* golden dataset with expected results; compare outputs to expected; run it as a regression pack on every change in CI/CD.
- *Feedback:* Right core. Add: per-class metrics and which error is costlier (fraud recall vs precision); a hard CI gate (fail below a
  threshold); production monitoring (weekly human review of a random sample, watch label distribution for drift); version prompts and
  model names so every result is traceable.
