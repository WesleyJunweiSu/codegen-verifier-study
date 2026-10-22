# A: thinking versus the iid pool at an 8192 output-token ceiling

Status: **FROZEN** (2026-10-22), **not launched**. Written with the [experiment-design](../../skills/experiment-design/SKILL.md) skill. Generation runs only on the owner's Windows host after the owner says to start and signs `approve --by Junwei` for each session. Nothing here authorizes a GPU launch.

## Card

**Run ID / parents / source commit.** `bigcode-cap8192-20261022`; sessions are `runs/bigcode-cap8192-20261022-s1` … `-s5`. Parents: `bigcode-iid-pool-20261018-c1` (sealed pool cb18ed2, scored and imported in f466444), `bigcode-budget-development-20261010` (inputs, seed namespace, model fingerprint), `bigcode-answer-budget-20261015` (the `original`, `no_trace` and `reserved` anchors). Source: the `main` commit that merges this card; every session plan records the SHA256 of the generator, scorer, workflow and this card.

**Question and hypothesis.** At 4096 output tokens per task, one thinking call scored 4/48 and the 4096-token iid pool with S2 scored 12/48 (P0, 2 wins and 10 losses). Thinking was cap-starved: 24 of 48 October15 `original` calls hit the cap, only 16 closed `</think>`, and 31 failures are `unclosed_thinking`. Is the P0 deficit a property of serial reasoning, or of a ceiling too low for this model to finish thinking? Hypothesis: at 8192 the thinking arm closes far more often and the gap to the pool narrows, but the pool (which also doubles) stays ahead or level.

**Strongest alternative explanations.**
1. Doubling the ceiling also doubles the pool, so a narrower gap could come from the pool saturating (S2 picks from a larger, more repetitive pool) rather than from thinking improving. The secondary contrasts `s2 8192 − s2 4096` and `reasoning8192 − original` separate the two.
2. Equal output tokens are not equal compute. A single 8192 thinking call attends over a longer context than ~20 short calls; wall time and VRAM are reported per arm, not matched.
3. Exposure: development48 has been used by four adaptive runs and the c1 per-candidate states are on `main`. This is adaptive development evidence and cannot become a confirmatory claim.
4. The thinking call reuses the October15 input and seed. If decoding is deterministic on this host the first 4096 tokens repeat the old trace, so `reasoning8192 − original` is close to a within-trace "what the extra 4096 tokens bought" contrast. If it is not deterministic, it is a fresh sample. The diagnostic `reasoning_repeats_october15_prefix` reports which.
5. Wall-time truncation. In October15, 12 of the 16 newly generated `original` calls stopped at the 300 s soft wall after about 3,500 tokens (about 12 tokens/s), not at the 4096 cap; the anchor `original` is therefore partly wall-censored, and `reasoning8192 − original` mixes the ceiling with that wall. Here the soft wall is 1,500 s: at the guard's minimum of 6 tokens/s a call reaches 8,192 tokens in 1,365 s, so a thinking call can only be cut by time if it also trips the speed guard. Truncations are counted and reported; they are never retried.

**Decision changed by the outcome.** Read once from the primary contrast (`reasoning8192 − s2_ast_cluster` at 8192, 48 tasks, unknowns kept) by `cap8192_score.decide`. A direction needs both identification bounds that exclude 0 and an exact two-sided McNemar p < 0.05 on the known discordant pairs. The bounds alone would pick a direction in about 62–69% of 48-task draws with no true difference (simulation in `docs/power-cap8192-20261022.md`); P0's 2 wins against 10 losses gives p = 0.039 and would pass.
- `reasoning_ahead` (lower bound > 0 and p < 0.05): the P0 result was a ceiling artifact. Next: content controls for the thinking trace at 8192 (the PR #5 filler redesign) before any final100 card.
- `pool_ahead` (upper bound < 0 and p < 0.05): the pool stays ahead even when thinking can finish. Next: external replication of P0 (second benchmark or model) before any further selector work.
- `no_detectable_difference` (otherwise): 48 tasks cannot rank the arms; the secondary contrasts report how much of the P0 gap closed. Next decision goes back to the owner (more tasks versus content controls).
- No adaptive change of rules, ceilings, arms or contrasts after any session starts.

**Estimand and metrics.** Primary: paired task-level success difference `reasoning8192 − s2_ast_cluster` (pool at 8192) over all 48 tasks; identification bounds plus the frozen bootstrap (seed 20261018, 10,000 draws, descriptive endpoints when unknowns exist). Secondary: `reasoning8192 − original` (4096), `s2_ast_cluster 8192 − s2 4096`, `reasoning8192 − reserved`, `reasoning8192 − s1`, `reasoning8192 − s3`. Exploratory: `s2 8192 − no_trace`. Diagnostics: thinking closure and cap hits at 8192, prefix repetition, new pool calls and tokens, soft-wall hits, lost calls, peak VRAM, pool oracle at 8192 (coverage, not a selected accuracy). Seven contrasts on one cohort; only the primary is read for the decision.

**Dataset and exposure.** BigCodeBench-Hard v0.1.4, the 48 development IDs in c1 enrollment order. Final100, MBPP reserve78 and confirmation180 untouched. No dataset download: inputs come from the parent's hash-bound `inputs.json`; hidden rows for scoring are the hash-bound c1 payload rows.

**Arms.** Same model (Qwen3-4B, parent fingerprint), dtype, sampling and seed namespace as the parents.
- **reasoning8192.** One thinking call per task with the October15 `original` input and seed (`seed_for(cfg, task, 'reasoning', 0)`), `max_new_tokens` 8192. Answer = the first fenced code block after the first `</think>`; unclosed thinking is ineligible (failure), as in October15.
- **pool8192.** The sealed c1 pool (exactly 4096 output tokens per task) continued with nonthinking calls at the next call index and the c1 seed rule, per-call cap `min(4096, remaining)`, until the task holds 8192 output tokens or 64 calls. S1, S2 and S3 are the sealed c1 rules unchanged, applied to the whole 8192 pool.
- **Anchors (cached, not regenerated).** `original`, `no_trace`, `reserved` from October15; `s2_4096` and `pool_oracle_4096` from c1.

**Schedule and budget matching.** Task-major: per task, its thinking call, then its pool calls, then the next task. An interrupted session therefore leaves complete pairs for every finished task. Both arms are capped at 8192 output tokens per task; the pool is ceiling-matched, not actual-use matched (actual use is reported per arm).

**Resources and ceilings.** Per session one `BoundedSession` launched through `scripts/keep_awake.py` and `scripts/launch_bounded.py`: 14,400 s absolute, 60 s closing reserve, 1,500 s soft wall plus 15 s hard grace per call, heartbeat 15 s. A call starts only if the session still has its closing reserve plus the full 1,500 s soft wall left, so the session end never truncates a thinking call. At most 5 sessions, 3,120 new calls and 589,824 new output tokens in total. Free GPU memory must be at least 9,216 MiB at start (never lowered). A call whose allocator peak exceeds 11.5 GiB, or which decodes at least 512 tokens below 6 tokens/s (the October17 spill signature), stops the session after it is recorded. Expected: 12 October15 traces ended naturally (35k tokens) and 36 were cut by the cap or the wall, so the thinking arm generates at most about 330k tokens; at the 12 to 16 tokens/s seen for long thinking traces that is 6 to 8 h at most. The pool extension is about 196k tokens at about 20 tokens/s, about 2.7 h. Expect 3 sessions; each loses up to 26 minutes at its end to the room rule. October15 peak allocation was 8.55 GiB at 4096; the extra 4096 tokens of KV cache add about 0.6 GiB. Paid API spend 0. Scoring: one dispatch (every job refuses a re-run attempt; a dispatch that fails in export ran no program and may be fixed and dispatched again, recorded) of `cap8192-score.yml`, eight jobs of at most 75 programs (the frozen c1 limit) and 2,400 driver seconds each in the restricted scorer container, then one analysis job.

**Probe before session 1.** After the owner says to start and before session 1, `scripts/cap8192.py probe` runs once on the host (GPU, about 15 minutes): one thinking decode on the longest development input (1,369 tokens) with EOS suppressed to the full 8,192 tokens, recording time and allocator memory every 512 tokens. The output text is discarded, never scored or reused, and the probe uses its own seed. `preflight` refuses session 1 unless the probe reached 8,192 tokens, stayed under the 11.5 GiB guard and never fell below 6 tokens/s in any segment. If it fails, the card goes back to the owner (smaller ceiling or chunked attention) before any data call.

**Resource-limited calls.** A call recorded with the soft wall reached, or tripping the memory/speed guard, is marked `resource_limited`. A resource-limited thinking call scores unknown (an infrastructure outcome, not a model failure). A resource-limited pool call is handled like a lost one (S2/S3 unknown for that task).

**Sessions and failure handling.** Session K is prepared only after session K−1 is closed (sealed or failure recorded); its plan binds the SHA256 of the full prefix. A call started but never recorded (crash, sleep, power loss) is charged at its cap and never reissued. A lost thinking call makes that task's `reasoning8192` unknown. A lost pool call makes S2 and S3 unknown for that task (the lost sample could have been chosen), S1 unknown when the loss precedes its pick, and the 8192 oracle unknown unless another sample succeeded. A call whose row was written before the process died (active-call record matching the last row) counts as recorded, not lost. A session that stops without any closing record (power loss, sleep) is closed through the [interruption-recovery](../../skills/interruption-recovery/SKILL.md) procedure before the next session is prepared: `scripts/cap8192.py propose-recovery --session K` writes `recovery-01/interruption-seal.json` and a review file, and the owner marks the review `reviewed_interrupted_partial_seal` after checking that no worker is alive. A refusal before a session starts (hash, commit, approval or runtime check) leaves no journal and exits 0, so the session number stays usable; `preflight` reports every such refusal first. A session that was prepared but never started is skipped by export. No automatic retry anywhere; no restart of a run directory that holds any journal file. If the owner stops before the schedule completes, unfinished tasks are `generation_incomplete` (unknown) in the affected arms and are reported.

**Freeze boundary.** This card, `configs/cap8192-development.json`, `src/verifier_study/cap8192.py`, `scripts/cap8192.py`, `scripts/cap8192_score.py`, `docker/cap8192/Dockerfile`, `.github/workflows/cap8192-score.yml` and `tests/test_cap8192.py` are merged before session 1 is prepared; each plan records their hashes and `verify` refuses any change. Selected answers are frozen in each session's `selected-decisions.json` before scoring, and `final-decisions.json` plus the payloads are written in the workflow's export job before any program runs.

**Result / limitations / next decision.** Results go to `docs/cap8192-results.md` and `runs/bigcode-cap8192-20261022/development-analysis.json` through a review branch pushed by the workflow. Limitations: adaptive exposed cohort; anchors and the 4096 pool are cached from earlier runs; equal output ceiling, not equal compute; 48 tasks.

Next authorized action: **merge this card and implementation. Then wait for the owner's word to run the probe and, if it passes, session 1.**

## Protocol critique (experiment-design review, 2026-10-22)

- The comparison is honest about what doubles: both arms get 8192. A thinking-only extension against the 4096 pool would have been easier to "win" and would confound the ceiling with the budget.
- The decision rests on 48 exposed tasks with at most one known-invalid reference (BigCodeBench/657, unknown in every arm). A null is the likely outcome if thinking closes more often but still fails; the secondary `reasoning8192 − original` is the contrast most likely to move, and it is reported but not used to decide.
- Reusing the October15 seed buys a near-within-trace diagnostic at no cost, but it makes the thinking arm's draw correlated with the old `original` failure pattern. The primary contrast is against the pool, which is unaffected.
- Multi-session runs are the main operational risk. The prefix hash chain, the lost-call charge and the resource guard are tested on CPU with a fake backend across two sessions (`tests/test_cap8192.py`); the real decode rate and memory at 8192 are only known after session 1.
- Scoring reuses c1 hidden rows and the c1 scorer unchanged; selected programs are re-scored even when c1 already scored them, and c1 states are reused only for the oracle diagnostic.
- Exit: `READY_FOR_FREEZE`. Prerequisite: owner launch approval per session. Not execution permission.
- An independent read-only code review before freeze found five defects, all fixed with tests:
  - The card, Dockerfile and workflow lacked `-text` and would have failed the hash check on Windows.
  - A refusal before start would have used up a session number.
  - A lost pool call was scored as known.
  - A power-loss session had no accepted closing record.
  - Export refused when a prepared session never started.
- It also found two smaller gaps, both fixed:
  - A row recorded just before death was counted as lost.
  - A re-run scoring attempt was not refused in the score jobs.
- It confirmed these are correct:
  - The thinking call matches October15 `original` except for `max_new_tokens`.
  - Replaying S1/S2/S3 over the c1 prefix reproduces the sealed c1 decisions on all 48 tasks.

## Amendment 1 (2026-10-22, before any probe, plan or session)

- **One approval for the schedule.** The owner may approve the whole schedule once with `scripts/campaign.py approve --by NAME` (spec `configs/campaign-cap8192.json`) instead of once per session. That approval binds this card, the config, the campaign spec and every source this card freezes, plus the campaign runner itself.
- **How the runner proceeds.** `scripts/campaign.py run`, under `keep_awake`, runs the probe and then sessions 1 to 5 in order. Each session is prepared, verified and preflighted exactly as above and generated through `launch_bounded`. Its method review records `basis` = the hash of the campaign approval.
- **When it stops.** The runner continues only after a session sealed `time_budget_exhausted`. It stops for the owner on anything else: probe or preflight not ready, guard stop, failure, refusal, an open session, or an owner stop request. It commits and pushes each step's records to main so progress is visible without the host.
- **What stays.** Per-session approval stays available. Calls, seeds, arms, ceilings, guards, scoring and decisions are unchanged.
