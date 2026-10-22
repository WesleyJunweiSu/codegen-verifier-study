# Task A phase 2: result and evidence review (2026-10-22)

Written with the [evidence-review](../skills/evidence-review/SKILL.md) skill after running the frozen `scripts/stop_or_switch.py` once on the scored iid pool c1 (main f466444). This is a same-agent skeptical pass, not independent peer review. Generated report: [stop-or-switch-phase2.md](stop-or-switch-phase2.md); data: `reports/stop-or-switch-phase2.json`.

## Freeze check

- `configs/stop-or-switch-development.json`, `src/verifier_study/stop_or_switch.py`, `src/verifier_study/reasoning_survival.py`, `configs/reasoning-survival-development.json` and `src/verifier_study/iid_pool.py` are byte-identical to commit b647dff (committed 2026-10-19 03:54Z). The c1 scoring workflow (run 39197286956) started at 03:59Z and its first results appeared at 04:03Z, so no parameter was chosen after a c1 score existed.
- The c1 per-task matrix and all 8 scoring batches (48 task rows) were read only through the frozen loader.
- At the full 4096 budget, the subset S2 reproduces the sealed S2 decision on all 48 tasks (test from b647dff).

## Claim mapping

| Claim | Saved | Recomputed independently | Verdict |
|---|---|---|---|
| At t = 1024 the rule switches 10 of 48 tasks | 10 | 10 | SUPPORTED_WITH_SCOPE |
| Policy 15 success / 30 failure / 3 unknown; reserved 11 / 34 / 3 | as stated | same, via a separate script that recomputes each switched outcome from the raw pool, the scoring rows and the sealed S2 code | SUPPORTED_WITH_SCOPE |
| Policy minus reserved: 4 known wins, 0 losses; full-48 worst-case bounds +6.25 to +10.42 pp | as stated | same; exact two-sided McNemar on 4 vs 0 gives p = 0.125 | SUPPORTED_WITH_SCOPE: development, not significant |
| Policy minus pool S2: 6 wins, 3 losses, +4.2 to +12.5 pp; minus original: 11 wins, 0 losses, +20.8 to +29.2 pp | as stated | same | SUPPORTED_WITH_SCOPE (secondary) |
| At t = 2048 the rule switches no task, so the policy equals reserved | 0 switches | same | SUPPORTED |
| Output tokens: policy 165,747 vs reserved 160,258 over 48 tasks (+3.4%); the switched tasks add 76 pool calls, each re-prefilling the prompt | as stated | same | SUPPORTED: equal 4096 ceiling, not equal compute |
| Task C on c1 (prospective): lambda = 1 equals the frozen c1 bounds for all four contrasts | as stated | equal to `development-analysis.json` | SUPPORTED |

## Is the rule doing the work? (post-hoc diagnostic, not prespecified)

The strongest alternative is that the pool simply beats the forced answer on many tasks, so any switching helps. It does not. Switching every task to the 3072-token pool subset gives a known net of only +1 task against `reserved`, over 45 tasks with known outcomes on both sides. A random set of 10 switched tasks gains +0.19 tasks on average. A gain of 4 or more occurs in 0.6% of 20,000 random draws (seed 20261022). The tasks the rule flags as unlikely to close are the ones where the forced answer fails and the pool succeeds. This diagnostic was designed after seeing the result, so it describes this cohort and is not a test.

## What the result does and does not show

- **Does:** on the exposed BigCodeBench development48 tasks, at a 4096 output-token ceiling, a rule that sees only the first 1024 thinking tokens (and the time-to-close of other tasks' traces) picked out traces where thinking was not paying off, and spending the rest of the budget on independent samples gained 4 tasks over the best fixed allocation, with no task lost.
- **Does not:** establish an effect beyond this cohort. Four discordant tasks give p = 0.125. The tasks are adaptively exposed, t = 1024 was chosen after phase 1 closure counts, the anchors and the pool come from different dates, and the result depends on one feature (4-gram repetition) with three bins of about 8 traces.
- The secondary t = 2048 arm switched nothing, so the rule is sensitive to the decision time with this n.

## Decision under the card

The card's positive branch applies in its narrow form: a development candidate. Its next step is phase 3 only if the switched-task count is too small to say anything, and it is: 10 switched tasks, 4 discordant. The more informative next evidence is replication of the frozen rule on independent tasks, for example the MBPP development cohort or an external benchmark, with the rule, feature, bins, alpha and t frozen as they are now. That needs new generation on the owner's GPU and is the owner's decision. No new claim enters the paper narrative from this result alone.

## Unresolved

- The October10 and October15 traces are pooled under an exchangeability assumption; only prefix consistency was checked.
- A cut pool sample is treated as ineligible rather than re-gated, which is conservative for the policy.
- Prior art on adaptive test-time compute allocation and conformal early stopping for LLM reasoning has not been searched; no novelty claim.
