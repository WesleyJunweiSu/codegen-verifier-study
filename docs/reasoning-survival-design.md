# Task A: when to stop reasoning and switch to independent sampling

Status: **PROPOSAL** (2026-10-19). Phase 1 is implemented and saved-only. Phases 2 and 3 are designs, not launched and not frozen. Chosen by the owner on 2026-10-19 as one of two tasks that connect this project to the conformal and survival methods of Larry Han's group (Brown Biostatistics and Data Science Institute). Written with the [experiment-design](../skills/experiment-design/SKILL.md) skill.

## Card

**Run ID / parents / source commit.** Phase 1 has no run directory; it reads saved traces. Parents: `bigcode-budget-development-20261010` (33 reasoning traces at 4096), `bigcode-answer-budget-20261015` (`original` at 4096 and `reserved_reason` at 3072), and later `bigcode-iid-pool-20261018-c1` (scored pool). A phase-2 run gets its own ID and card when frozen.

**Question and hypothesis.** The research question asks when extra serial reasoning adds information beyond compute. A practical form: at decision time *t* tokens into a trace that is still thinking, can a rule with a coverage guarantee tell that the trace will not close inside the thinking budget, so the remaining budget is better spent on independent samples? Hypothesis: features of the trace history (for example, repetition loops) separate traces that will close soon from traces that will not. A conditional switch then matches or beats both fixed allocations at the same output-token ceiling.

**Method link.** Treat a trace as a time-to-event process. The event is the first closing-think token, administrative censoring is the token cap, and the decision time is the number of thinking tokens already spent. The bound follows conformalized survival analysis (Candes, Lei and Ren 2023) with the survivor-conditional, history-aware target of Wang, Levis, Yang and Han, "History-Aware Conformal Prediction Sets for Censored Time-to-Event Outcomes" (NeurIPS 2026, [arXiv:2605.06581](https://arxiv.org/abs/2605.06581)). Calibration is Mondrian within bins of the history feature, in the spirit of group-conditional conformal inference (Gao, Gilbert and Han, ICML 2025). Guarantee: P(min(T, h) >= L | T > t) >= 1 - alpha, for exchangeable traces.

**Strongest alternative explanations.**
1. The cap, not the content: a trace that does not close by 3072 may still produce useful content; non-closure is not failure. Hence phase 3 measures accuracy, not closure.
2. Task difficulty: hard tasks both think longer and fail under any allocation. A switch policy can look good only because it gives up on hopeless tasks. The policy is compared with both fixed allocations on the same tasks.
3. Wall-clock censoring: 11 of 48 traces stopped on the 300 s soft wall before 4096. Below the 3072 horizon this does not matter, but beyond it the censoring may depend on speed. Phase 2 must record it and either model it or keep the horizon below it.
4. Exchangeability: traces from different dates and runs are pooled. Phase 2 uses one run.

**Decision changed by the outcome.**
- Phase 3 policy at least as accurate as the better fixed allocation, at equal or lower output tokens, with few premature switches: a development candidate. Next: replicate on an independent benchmark or model before any claim.
- Policy no better than the better fixed allocation: closure prediction does not translate into accuracy here. Report it; do not tune the feature after seeing labels.
- Bounds trivial because n is small: inconclusive; the design needs more traces, not a different feature.

## Phase 1 (implemented, saved-only)

`scripts/reasoning_survival.py` with `configs/reasoning-survival-development.json`; results in [reasoning-survival-phase1.md](reasoning-survival-phase1.md) and `reports/reasoning-survival-phase1-20261019.json`; tests in `tests/test_reasoning_survival.py`. No correctness labels are read.

Findings that change the phase-2 design:
- The 3072-capped `reserved_reason` traces are exact prefix replays of the 4096 traces with the same input and seed. After deduplication there are only 48 unique traces, one per task, and all 49 merged duplicates agree on their shared prefix.
- No trace closes before 1024 tokens. Only 9 close by 3072 and 16 by 4096. The curve says about 63% are still thinking near 4096.
- The bound runs end to end but n is about 24 traces per fold and about 8 per bin, so any switch count it reports is a pipeline check, not evidence.

## Phase 2 (design; needs the owner's GPU after iid pool c1 is sealed and scored)

- **Data.** BigCodeBench development48 only. Several new seeds per task in the reasoning template of `configs/bigcode-budget-development.json`, with a higher thinking cap (8192 proposed) so that the tail beyond 4096 is observed rather than extrapolated. Seeds come from a new namespace so no existing trace is replayed.
- **Memory first.** An 8192-token continuation on a 12 GB card must be measured before freezing; the 4096 measurement does not imply it fits. If it does not fit under the 9216 MiB guard, the cap stays at 4096 and more seeds are used instead.
- **Ceilings (to be frozen in its own card).** For example 2 seeds x 48 tasks x 8192 tokens is about 786k output tokens, roughly 9 h at about 24 tokens/s, so it needs several bounded sessions of at most 4 h each, `BoundedSession` and `launch_bounded.py`, no automatic retry. Zero paid compute.
- **Recorded per trace.** Output IDs, first-close position, cap, soft-wall stop, EOS, wall time.

## Phase 3 (design; saved-only once phases 2 and the c1 scoring exist)

Offline policy evaluation on fixed samples at the 4096 output-token ceiling. For each task: reasoning trace outcome, scored iid pool candidates, and the trace's history at each decision time. The switch policy at *t* uses the remaining `4096 - t` tokens on pool samples in their recorded order, selected with the frozen S2 selector. Compare with all-reasoning and all-pool on the same 48 tasks: full-48 paired success/failure/unknown, known wins and losses, identification bounds, and the task-C sensitivity curves. Policy choices (feature, bins, decision times, alpha) are cross-fitted by task and frozen before reading labels. This is adaptive development evidence on exposed tasks; a positive result is a reason to replicate on independent tasks.

## Boundaries

No MBPP confirmation180, reserve78 or BigCodeBench final100 data. No program execution outside the restricted Linux Docker scorer. Phase 2 starts only with the owner's own approval record, after the current iid pool run is sealed. This card claims no novelty: conformal methods for LLM outputs have prior work, and a code-domain prior-art check is part of phase 3.
