# Task A: when to stop reasoning and switch to independent sampling

Status: **PROPOSAL, revised after the 2026-10-19 review pass.** Phase 1 is implemented and saved-only. Phase 2 (offline policy evaluation on existing samples) is implemented and frozen in `configs/stop-or-switch-development.json` before any iid pool c1 score exists; it runs once c1 is sealed and scored. Phase 3 (new GPU traces) is a conditional design, not frozen. Chosen by the owner on 2026-10-19 as one of two tasks that connect this project to the conformal and survival methods of Larry Han's group (Brown Biostatistics and Data Science Institute). Written with the [experiment-design](../skills/experiment-design/SKILL.md) skill.

## Card

**Run ID / parents / source commit.** Phases 1 and 2 have no run directory; they read saved artifacts. Parents: `bigcode-budget-development-20261010` (33 reasoning traces at 4096), `bigcode-answer-budget-20261015` (`original` at 4096 and the `reserved` arm: thinking at most 3072, then an answer of at most 1024), and `bigcode-iid-pool-20261018-c1` (scored pool). A phase-3 run gets its own ID and card if it is ever frozen.

**Question and hypothesis.** The research question asks when extra serial reasoning adds information beyond compute. A practical form: at decision time *t* tokens into a trace that is still thinking, can a rule with a coverage guarantee tell that the trace will not close inside the thinking budget, so the remaining budget is better spent on independent samples? Hypothesis: features of the trace history (for example, repetition loops) separate traces that will close soon from traces that will not. A conditional switch then matches or beats the best fixed allocation at the same 4096 output-token ceiling.

**The control that matters (review finding).** The strongest existing fixed allocation is not plain reasoning but the October15 `reserved` arm, which forces an answer after 3072 thinking tokens: it beat `original` with 7 known wins and 0 losses (worst-case bounds +12.5 to +20.8 pp, `docs/answer-budget-results.md`). The policy must beat `reserved`, not just `original`. Because the `reserved` thinking stage is an exact prefix replay of the same trace, the policy's continue branch *is* the `reserved` outcome, so policy minus `reserved` differs only on switched tasks and is exactly zero elsewhere.

**Method link.** Treat a trace as a time-to-event process. The event is the first closing-think token, administrative censoring is the token cap, and the decision time is the number of thinking tokens already spent. The bound follows conformalized survival analysis (Candes, Lei and Ren 2023) with the survivor-conditional, history-aware target of Wang, Levis, Yang and Han, "History-Aware Conformal Prediction Sets for Censored Time-to-Event Outcomes" (NeurIPS 2026, [arXiv:2605.06581](https://arxiv.org/abs/2605.06581)). Calibration is Mondrian within bins of the history feature, in the spirit of group-conditional conformal inference (Gao, Gilbert and Han, ICML 2025). Guarantee: P(min(T, h) >= L | T > t) >= 1 - alpha, for exchangeable traces.

**Strongest alternative explanations.**
1. The cap, not the content: a trace that does not close by 3072 may still produce useful content; non-closure is not failure. Hence phase 2 measures accuracy, not closure.
2. Task difficulty: hard tasks both think longer and fail under any allocation. A switch policy can look good only because it gives up on hopeless tasks. The policy is compared with both fixed allocations on the same tasks.
3. Wall-clock censoring: 11 of 48 traces stopped on the 300 s soft wall before 4096. Below the 3072 horizon this does not matter, but beyond it the censoring may depend on speed. Phase 3 must record it and either model it or keep the horizon below it.
4. Exchangeability: traces from different dates and runs are pooled (all 48 kept traces passed the prefix-consistency check). Phase 3 would use one run.

**Decision changed by the outcome.**
- Phase 2 policy above `reserved` with known wins on switched tasks and no known losses: a development candidate. Next: phase 3 traces only if the switched-task count is too small to say anything, then an independent benchmark or model before any claim.
- Policy no better than the better fixed allocation: closure prediction does not translate into accuracy here. Report it; do not tune the feature after seeing labels.
- Bounds trivial because n is small: inconclusive; the design needs more traces, not a different feature.

## Phase 1 (implemented, saved-only)

`scripts/reasoning_survival.py` with `configs/reasoning-survival-development.json`; results in [reasoning-survival-phase1.md](reasoning-survival-phase1.md) and `reports/reasoning-survival-phase1-20261019.json`; tests in `tests/test_reasoning_survival.py`. No correctness labels are read.

Findings that change the phase-2 design:
- The 3072-capped `reserved_reason` traces are exact prefix replays of the 4096 traces with the same input and seed. After deduplication there are only 48 unique traces, one per task, and all 49 merged duplicates agree on their shared prefix.
- No trace closes before 1024 tokens. Only 9 close by 3072 and 16 by 4096. The curve says about 63% are still thinking near 4096.
- The bound runs end to end but n is about 24 traces per fold and about 8 per bin, so any switch count it reports is a pipeline check, not evidence.

## Phase 2 (implemented and frozen; runs after iid pool c1 is sealed and scored)

`scripts/stop_or_switch.py`, `src/verifier_study/stop_or_switch.py`, `configs/stop-or-switch-development.json`, tests in `tests/test_stop_or_switch.py`. Until the c1 seal, per-task matrix and scoring artifacts are committed it prints the missing inputs and writes nothing. No new generation and no new scoring.

- **Arms (all at most 4096 output tokens per task, 48 tasks).** `policy`; `reserved` (October15, cached); `pool_s2` (c1 S2 on the full pool); `original` (October15, cached).
- **Policy at t.** The phase-1 cross-fitted conformal bound (alpha 0.1, horizon = budget = 3072, two task folds) decides per task. Continue: the `reserved` outcome. Switch: discard the t thinking tokens and run the frozen S2 selector on the c1 pool samples that fit 4096 - t tokens in call order. A sample that would be cut is ineligible and charged. If the recorded pool ends before that budget and is incomplete, the outcome is unknown.
- **Primary.** Policy minus `reserved` at t = 1024. Secondary: t = 2048, policy minus `pool_s2`, policy minus `original`. Full-48 success/failure/unknown, paired matrices, known wins and losses, worst-case bounds and a MAR point; task-C sensitivity curves can be applied to the saved matrix.
- **Disclosed adaptivity.** t = 1024 was chosen after phase 1 showed closure counts, but no correctness label. Everything in the config is fixed before any c1 score is read.
- **Expected information.** Phase 1 suggests roughly 10 tasks switch at 1024, so the contrast can move on at most those tasks. A null result is inconclusive, not a refutation.

### Phase 2 result (run once 2026-10-22 on the scored c1 pool)

Report [stop-or-switch-phase2.md](stop-or-switch-phase2.md); review [stop-or-switch-phase2-review.md](stop-or-switch-phase2-review.md). At t = 1024 the rule switched 10 of 48 tasks. Policy 15 success / 30 failure / 3 unknown against `reserved` 11 / 34 / 3: 4 known wins, 0 losses, worst-case bounds +6.25 to +10.42 pp, exact McNemar p = 0.125. At t = 2048 nothing switched, so the policy equals `reserved`. A post-hoc check, not prespecified: switching every task gives a net of only +1, and a random 10-task switch gains 4 or more in 0.6% of draws, so the gain comes from which tasks the rule picks. Development candidate only. The next informative step is the frozen rule on independent tasks (owner's decision, needs GPU), not phase 3 alone.

## Phase 3 (conditional design; needs the owner's GPU)

Only if phase 2 is promising but has too few switched tasks. Default: more seeds per task in the reasoning template at the already measured 4096 cap, which also needs answer scoring in the restricted Docker scorer. An 8192 cap would identify the tail beyond 4096, a different estimand from the stop-or-switch decision; it needs a memory measurement first and roughly doubles the cost. Example ceiling: 2 seeds x 48 tasks x 4096 tokens is about 393k output tokens, roughly 4.5 h at about 24 tokens/s, in bounded sessions of at most 4 h, `BoundedSession` and `launch_bounded.py`, no automatic retry, zero paid compute.

## Boundaries

No MBPP confirmation180, reserve78 or BigCodeBench final100 data. No program execution outside the restricted Linux Docker scorer. Phase 3 starts only with the owner's own approval record, after the current iid pool run is sealed. This card claims no novelty: conformal methods for LLM outputs and adaptive test-time compute allocation both have prior work, and a code-domain prior-art check comes before any write-up.
