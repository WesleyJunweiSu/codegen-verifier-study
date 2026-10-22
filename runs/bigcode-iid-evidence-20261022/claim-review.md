# Claim review: bigcode-iid-evidence-20261022

Evidence review per [evidence-review](../../skills/evidence-review/SKILL.md), 2026-10-22. Workflow `iid-evidence.yml` run 39729887433 (the only dispatch), source `main` 239515b. A local re-run of `select` and `analyze` from the committed probe artifacts reproduced `selector-decisions.json` and `development-analysis.json` exactly.

| Artifact | SHA256 |
| --- | --- |
| selector-decisions.json | 2503b38f88712aa675b2fc505a1bfef599c5fefd794a9fff6f70a550ff733fe1 |
| development-analysis.json | 6db5f8709f17a93b57434b81b4809bc7a377cce4108af2f37bdcdfbfa3f15c2c |
| probe-inputs/inputs-manifest.json | 468665c99b2047973777fec3372571d76b9559a263bddede624a9bd9d4ca81ae |
| docs/iid-evidence-results.md | e76f3ea6389055ce3f7c37525c71a65f71d9a7695a810fd4e3b9c9fdf8f19bae |

Probes: 393 of 393 unique programs ran (8 batches, 137.5 to 236.6 driver seconds each); 389 reported, 4 did not (no probe record; ranked last by rule).

## C1. Running public examples does not detectably improve selection on this pool

- Primary E1 minus S2: E1 13/34/1, S2 12/35/1; 2 known wins (BigCodeBench/199, /870), 1 known loss (/999); bounds [0.00, 4.17] pp; bootstrap lower endpoint [−8.33, 8.33], upper [−4.17, 12.50] (descriptive).
- E2 minus S2: 1 win, 1 loss, [−2.08, 2.08]. E1 changed the pick on 7 tasks, E2 on 5. Probes separated behaviours on 21 tasks; an expected output matched on 20.
- Frozen decision: **null** (lower bound not above 0).
- Verdict: **SUPPORTED_WITH_SCOPE**. Permitted wording: "On the fixed c1 pool, selecting by the task's own public examples added one net task over AST clustering (13 vs 12 of 48), within the identification bounds of no effect; at most 6 more tasks were reachable." Not permitted: "execution evidence does not help" in general; the examples are partial oracles.

## C2. E1 against the anchors (secondary, exploratory)

- E1 minus original: 11 wins, 2 losses, [16.67, 20.83] pp; same scope as the c1 claim (cap-starved reasoning at 4096).
- E1 minus no_trace: 4/3, [0.00, 4.17]. E1 minus reserved: 7/5, [−2.08, 6.25] (exploratory).
- Verdict: **SUPPORTED_WITH_SCOPE** only as restating c1; adds no new contrast evidence.

Protected sets untouched; no generation, GPU or host execution of candidate code.
