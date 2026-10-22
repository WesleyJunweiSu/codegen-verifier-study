# Review pass: tasks A and C (PR #6), 2026-10-19

Written with the [evidence-review](../skills/evidence-review/SKILL.md) and [experiment-design](../skills/experiment-design/SKILL.md) skills, at the owner's request ("review first, then the next step"). A same-agent skeptical pass, not independent peer review. Reviewed commit `f574a1c`; corrections land in the next commit on the same branch.

## Recomputed claims

| Claim | Method | Saved | Recomputed | Verdict |
|---|---|---|---|---|
| 48 unique traces after deduplication, one per task | Independent script over the raw generation files, keyed by input hash and seed, without the new module | 48 / 48 tasks | 48 / 48 | SUPPORTED_WITH_SCOPE |
| No trace closes before 1024; 2 by 2048; 9 by 3072; 16 by 4096 | Same independent script | 0 / 2 / 9 / 16 | 0 / 2 / 9 / 16 | SUPPORTED_WITH_SCOPE |
| Stops: 21 at the cap, 11 on the soft wall | Same | 21 / 11 | 21 / 11 | SUPPORTED_WITH_SCOPE |
| Soft-wall stops do not affect the 3072 horizon | Shortest soft-wall trace | not stated | 3473 tokens | SUPPORTED (now stated) |
| reserved_reason rows are prefix replays of the 4096 traces | Deduplication prefix check | 0 inconsistent of 49 merged | same | SUPPORTED_WITH_SCOPE |
| lambda = 1 reproduces the frozen worst-case bounds (October15, October17) | Unit test against the saved `development-analysis.json` | equal | equal | SUPPORTED |
| October17 primary interval stays positive up to lambda 0.2, contains 0 from 0.3 | Saved curve | +5.8 to +21.6; -0.3 to +22.3 | same | SUPPORTED_WITH_SCOPE: retrospective, and the filler arm remains a confounded control |
| Phase-1 switch counts (10 at t = 1024, 0 premature) | Saved report | as stated | same | Pipeline check only: about 8 traces per bin; no evidence |

## Findings and corrections

1. **Missing control (design, fixed).** Task A compared the policy with plain reasoning and the pool, but the strongest existing fixed allocation at 4096 is the October15 `reserved` arm (+12.5 to +20.8 pp over `original`). The card now makes policy minus `reserved` the primary contrast. Because `reserved` thinking is a prefix replay of the same trace, the continue branch equals the `reserved` outcome, and the primary contrast is exactly zero on continued tasks.
2. **Phase order (design, fixed).** The original plan asked for new GPU traces before any accuracy check. The offline policy evaluation needs no new generation, only the c1 pool and its full scoring. It is now phase 2, implemented and frozen before any c1 score exists. New traces become a conditional phase 3, and the default is more seeds at the measured 4096 cap rather than an 8192 cap with unmeasured memory.
3. **Silent MAR on reasonless unknowns (code, fixed).** The reason-based sensitivity curve treated an unknown cell without a recorded reason as non-informative. The c1 selector cells carry no reason, so that curve would have quietly understated the uncertainty. The curve is now skipped whenever any unknown cell in the contrast lacks a reason; a test covers it.
4. **c1 input path (prospective amendment).** Set to the per-task matrix that `scripts/analyze_iid_pool.py` (PR #4) writes, before any c1 scoring; contrasts, grid and curves unchanged.
5. **Correlated cells in bounds (code, fixed).** Bounding policy and `reserved` independently would have widened the primary interval on continued tasks with an unknown outcome. Those rows now contribute exactly zero. Other contrasts stay independently bounded, which is valid but can be wider than sharp; this is documented.

## Re-check after the c1 seal (merge of main cb18ed2)

- The sealed c1 pools load through the frozen `pool()` validation: 406 new rows, 503 samples, all 48 pools complete, so every switched subset at 3072 tokens is determined.
- At the full 4096 budget, S2 on the budget subset reproduces the sealed c1 S2 decision for all 48 tasks (new test). No c1 score existed or was read.

## Unresolved

- n is 48 tasks with about 10 expected switches; any phase-2 outcome is adaptive development evidence and likely inconclusive.
- Pooling October10 and October15 traces assumes exchangeability; only prefix consistency was checked.
- A cut pool sample is treated as ineligible rather than re-gated, which is conservative for the policy.
- Prior art for conformal or adaptive compute allocation in code generation has not been searched; no novelty claim.
