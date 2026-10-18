# P0: complete budget-matched independent-sampling pool on BigCodeBench development48

Status: **READY_FOR_LAUNCH** (2026-10-18). Frozen, not launched. Written with the [experiment-design](../../skills/experiment-design/SKILL.md) skill. The owner chose this experiment; launch needs the owner's own `python -B scripts/iid_pool.py approve --by <name>` record committed at HEAD.

## Card

**Run ID / parent runs / source commit.** `bigcode-iid-pool-20261018`. Parents: `bigcode-budget-development-20261010` (same config, seed namespace and 33 cached iid index-0 samples), `bigcode-answer-budget-20261015` (reasoning `original` and single-shot `no_trace` anchors), `bigcode-trace-content-20261017` (closed, inconclusive). Source: `main` at the commit that freezes this card.

**Question and hypothesis.** At an equal per-task output-token ceiling (4096), does a pool of independent nonthinking samples plus a fixed, execution-free selector solve more of the 48 tasks than one reasoning-mode answer? The parent run never measured this: its iid arm stopped after round 1 when the 7200 s session expired (33/48 tasks, one sample each), so "first-valid iid" was effectively single-shot. The ledger still lists the full budgeted pool as unresolved.

**Strongest alternative explanations.**
1. Reasoning is cap-starved, not content-poor: in the parent run 22 of 33 reasoning calls never closed their thinking block and 24 hit the 4096-token cap. A pool advantage may say "4096 is too small for thinking", not "sampling beats thinking".
2. Equal output caps are not equal compute. The pool re-prefills the prompt per call (median input 399 tokens, about 9 calls per task); reasoning decodes one long sequence. Report both output tokens and a prefill-plus-decode token proxy; claim no FLOP equality.
3. Selector weakness: a pool can contain a correct candidate that a non-executing selector misses. Hence pool-oracle coverage as a diagnostic, never as a selected accuracy.
4. Cross-date runtime drift between the October15 anchors and the new pool. Launch only if the recorded torch/transformers/tokenizers versions and checkpoint fingerprint match the parent exactly.

**Decision changed by the outcome.**
- Pool (S2) clearly above reasoning, and oracle coverage well above both: on this model/domain, allocating the budget to independent samples beats serial reasoning. Next: replicate on an independent benchmark or second model (P0 external validity) before any paper claim.
- S2 ≈ S1 ≈ single-shot `no_trace` while oracle coverage is high: the value is in the pool but non-executing selection cannot reach it. Next: an execution-evidence selector on this fixed pool (P1, VeriHarness-style evidence/falsify), no new generation.
- Reasoning ≥ pool: serial compute is not dominated here. Next: redesign the filler control so prefill cannot hit the soft wall and revisit trace content.
- Ambiguous (bounds straddle zero): report as such; do not extend the cohort adaptively.

**Estimand and metrics.** Primary: paired task-level success difference, reasoning `original` (October15, cached) minus pool selector S2, over all 48 with unknowns kept. Secondary: S1 and S3 against the same anchor; single-shot `no_trace` (October15) as the one-sample reference. Diagnostic only: pool-oracle coverage (any pool candidate passes).

**Dataset and exposure.** BigCodeBench-Hard v0.1.4, revision `298d2cc7b96612e15e47313c3603ee124cee0c1f`, the existing 48 development IDs in enrollment order (`runs/bigcode-public-enrollment-20261007/enrollment.json`). All 48 are already exposed by three adaptive runs: this is development evidence on 48 independent tasks, not confirmation. Final100, MBPP reserve78 and confirmation180 are untouched.

**Arms, seeds, stopping rule.**
- Pool: nonthinking template and sampling identical to `configs/bigcode-budget-development.json` (temperature 0.6, top-p 0.95, top-k 20). Call *i* of task *t* uses `seed_for(cfg, t, 'iid', i)` in the parent namespace, so the 33 cached index-0 samples are reused after input-hash, seed, model and package checks; every other sample is new. Each task samples until its 4096 output tokens are spent (`max_new_tokens = min(4096, remaining)`) or 32 calls. Rounds visit tasks in enrollment order; selection never stops sampling.
- Anchors (cached, not regenerated): reasoning `original` and single-shot `no_trace` from October15, scored outcomes reused as recorded (509/1039/657 unknowns unchanged).

**Selectors (frozen before any hidden projection; visible-only; no candidate execution).**
- S1 first eligible by call index (parent policy).
- S2 largest cluster of eligible candidates by normalized AST (comments, docstrings and formatting removed); ties go to the lowest call index.
- S3 one eligible candidate drawn with a fixed seed: a no-information selector baseline.

**Resource ceilings.** Generation: at most 1536 calls and 196,608 output tokens over 48 tasks (about 181k new after the cache); one `BoundedSession` of at most 14,400 s including model load, 300 s soft / 15 s grace per call, 60 s closing reserve, 15 s heartbeat, 9216 MiB free-memory guard, BF16, launched via `scripts/launch_bounded.py`, zero automatic retries. Expected about 2.5 h at the empty-arm rate seen on October17 (about 23 tokens/s). Paid GPU/API: 0. Scoring: complete-pool scoring in the existing restricted Docker workflow pattern, at most 600 program runs (references plus every eligible pool candidate), at most 8 batches of 6 tasks, at most 2400 driver seconds and 55 job-minutes per batch, one dispatch per batch, no retries. This needs a new scoring release config; the existing 144-program release does not cover it.

**Implementation (written 2026-10-18, CPU-verified, not launched).** New files only: `configs/iid-pool-development.json`, `src/verifier_study/iid_pool.py` (pure schedule replay, budget checks, S1/S2/S3), `scripts/iid_pool.py` (`prepare` / `verify` / `generate` on `BoundedSession`, reusing the parent's frozen inputs, `extract_and_gate` and fingerprint check), `tests/test_iid_pool.py` (schedule, selectors, real-artifact `prepare`, fake-backend generation to seal, VRAM guard). Selectors run inside `generate` and are frozen in `selected-decisions.json` and `pool-manifest.json` together with the seal, so no separate selection script exists. `generate` refuses to start unless sources, plan, inputs, cache and `method-review.json` (`generation_ready: true`, matching `plan_sha256`) are committed at HEAD and the Python/package versions equal the parent's. The complete-pool scoring release and workflow are a separate later step, written before any hidden projection. No edits to frozen generators, parent journals or the existing scoring release. Interruption follows [interruption-recovery](../../skills/interruption-recovery/SKILL.md); with round-major order an interrupted run leaves S1 decided for every task that has an eligible sample and S2/S3 unknown for unfinished pools.

**Freeze boundary.** Generation, all three selectors' decisions and the pool manifest are hashed and committed before any reference/test projection. Scoring reads only frozen decisions and the frozen pool. The scoring release (`configs/iid-pool-scoring-release.json`, `scripts/iid_pool_score.py`, `src/verifier_study/iid_pool_scoring.py`, `docker/iid-pool/Dockerfile`, `.github/workflows/iid-pool-score.yml`) was written and hashed before generation; its hash is recorded in `plan.json` as `scoring_release_sha256_at_prepare`. Program order within each batch: every task's reference and selected candidates first, then the remaining pool, so the selector outcomes are protected if a batch runs out of its 75-program or 2400 s budget; such leftovers make only the oracle diagnostic unknown. Payloads are repacked from the October15 projected cache (eight batches of six), never from a new dataset read.

**Uncertainty and denominators.** Full-48 success/failure/unknown per arm and selector; paired wins/losses; sharp identification bounds with unknowns; task bootstrap (10,000 draws, seed 20261018) as descriptive endpoint sensitivity only. Three selectors and one diagnostic are prespecified; no additional selector is added after seeing labels. Every call, failed or truncated, stays in the cost table.

**Result / limitations / next decision.** To be filled after the batch.

## Protocol critique (same-agent review pass)

- The reasoning anchor is from another date and session. Fair only if the runtime fingerprint matches; otherwise it becomes a cross-runtime comparison and the card must say so before launch.
- The 4096 ceiling handicaps reasoning (alternative 1). A follow-up with a larger shared ceiling would separate "cap" from "mode", but it costs about 4x and is out of scope here.
- n = 48 exposed tasks gives wide bounds; a positive result is a reason to replicate, not a finding.
- S2 is non-executing by design. An execution-based selector would be stronger but is the next experiment, not this one.

Next authorized action: **owner `approve`, commit, `preflight`, then one `launch_bounded` generate on the Windows host.** No automatic retry.
