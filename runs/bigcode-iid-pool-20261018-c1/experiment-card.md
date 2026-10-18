# P0 continuation: complete the budget-matched iid pool after the October18 sleep interruption

Status: **READY_FOR_LAUNCH** (2026-10-19). Frozen, not launched. Continuation of [bigcode-iid-pool-20261018](../bigcode-iid-pool-20261018/experiment-card.md), whose card, hypothesis, arms, selectors, scoring release and decision rules apply unchanged. This card records only what differs. Launch needs the owner's own `approve --config configs/iid-pool-development-c1.json --by <name>` record committed at HEAD.

## What happened to the first run

- Launched 2026-10-18 08:10:50Z on the Windows host (source 7033a9f). Calls 1–63 took 1,136 s in total, about 18 s each, 24.5 output tokens/s; the last heartbeat is 08:30:36Z.
- Call 64 (BigCodeBench/199, index 2) ran 42,207 s of wall clock: the laptop slept from about 08:31Z to 20:13Z. On wake the soft deadline cut the call at 354 tokens, the loop saw the session reserve reached, wrote `selected-decisions.json` and `pool-manifest.json`, and `close()` raised `absolute_finalization_deadline` (`failure.json` type FinalizationDeadline). No call was lost; `run_state.py classify` shows `failed_recorded`, 64 recorded calls, 28,167 output tokens.
- Disposition per [interruption-recovery](../../skills/interruption-recovery/SKILL.md): the deadline expired, so further generation is a new run id with its own card and budget. The first run is never restarted, its budget is not reset and its journals stay as committed (f63948d).

## What this run reuses

- The 33 parent index-0 samples (unchanged `cached-pool.json`) and the first run's 64 rows, frozen as `prior-pool.json` after `validate_rows` replays them as exactly the first 64 calls of the round-major schedule. Hashes of the prior plan, generations and failure record are pinned in the config.
- Call 64 is kept as recorded: a 354-token, ineligible sample charged to task 199's budget. Dropping or regenerating it would be a post-hoc edit of a saved call; keeping it costs task 199 one ineligible sample and 354 tokens, and cannot affect S2/S3/oracle.
- Position after the prior rows: 43,361 of 196,608 output tokens spent, every task at 2–3 samples, no pool complete; first new call BigCodeBench/579 index 2 with 3,221 tokens remaining.

## What differs

- **Sleep guard.** The launcher is wrapped in `scripts/keep_awake.py`, which holds a Windows system power request (`ES_SYSTEM_REQUIRED`) for the life of the session. This blocks idle sleep; the owner still must not close the lid or sleep manually.
- **Budget.** Same per-task ceilings (4,096 tokens, 32 calls) and the same global ceilings (1,536 calls, 196,608 tokens) counted over prior plus new rows, so the total pool can never exceed the original card. Expected new work: about 153k output tokens, roughly 1 h 45 min at the observed rate plus prefill, inside one 14,400 s session.
- **Scoring.** The scoring release is re-frozen to bind this run id, its config and this card (archive of the previous release kept). `iid_pool_score.py` verifies `prior-pool.json` against the plan and replays decisions over prior plus new rows. Program ceilings, batch layout, selectors, analysis and the October15 anchors are unchanged.

## Critique

- Reusing the prior rows is design-neutral: every sample is `seed_for(cfg, task, 'iid', index)` in the parent namespace and the schedule is deterministic, so the continuation produces the same pool the first run would have, up to the one truncated call.
- The interruption itself carries no information about outcomes (it happened before any scoring), so it does not create an adaptive-selection problem.
- Cross-session runtime drift is checked by `preflight`/`runtime_matches` against the same pins.

Next authorized action: **owner `approve`, commit, `preflight`, then one `keep_awake` + `launch_bounded` generate on the Windows host.** No automatic retry.
