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
