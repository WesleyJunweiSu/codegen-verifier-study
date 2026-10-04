# Trace replay: context helps on some exposed development tasks

2026-10-04. Qwen3-4B BF16,14 already-used MBPP+ development tasks,56 newly generated answers. [Frozen method](trace-replay-pilot.md), [raw summary](../runs/mbpp-trace-replay-development-20261004/summary.json), [audit](../runs/mbpp-trace-replay-development-20261004/audit-results.json). Protocol commit7bcadf8 preceded generation; answer/decision freeze416dbd6 preceded [restricted scoring37238537511](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/37238537511).

## Result and scope

Observed-trace replay answers5/14 correctly, half-trace4/14, no-trace1/14 and equal-length filler1/14. The primary observed-versus-filler contrast has4 wins and0 losses: +28.57 percentage points on this selected development cohort. This is preliminary evidence of answer dependence on supplied context content. It does **not** establish faithful internal reasoning, a compute-separated effect, improved full-cohort system accuracy, or independent replication.

| Supplied context | Correct /14 | Parses /14 | Answer cap hits | Input tokens | New output tokens | Recorded model seconds |
|---|---:|---:|---:|---:|---:|---:|
| Observed trace | 5 | 14 | 0 | 19,465 | 637 | 42.27 |
| No trace | 1 | 13 | 1 | 1,516 | 1,236 | 55.88 |
| Half trace | 4 | 14 | 0 | 10,489 | 574 | 28.95 |
| Equal-token filler | 1 | 13 | 1 | 19,465 | 1,170 | 66.02 |

Total new generation:50,935 input tokens,3,617 output tokens,193.11 recorded model seconds;211.47 seconds including initialization and checkpoint overhead. Peak allocated GPU memory9,946,995,200 bytes (9.26GiB); local paid spend0. Reused source generation additionally cost1,446 input/18,241 output tokens and1,035.10 recorded model seconds. Prefill and serial decoding differ; do not claim end-to-end token or compute savings from replay alone. The shared512 cap does not make actual output cost equal.

## Paired correctness matrix

1 means passes both official base and plus tests;0 means failure. Source completion is a pre-existing descriptive stratum, not randomized task difficulty.

| Task | Source closed | Observed | No trace | Half | Filler |
|---|---|---:|---:|---:|---:|
| Mbpp/137 | yes | 0 | 0 | 0 | 0 |
| Mbpp/777 | no | 0 | 1 | 0 | 0 |
| Mbpp/801 | yes | 1 | 0 | 1 | 0 |
| Mbpp/103 | no | 0 | 0 | 0 | 0 |
| Mbpp/126 | no | 0 | 0 | 0 | 0 |
| Mbpp/235 | no | 0 | 0 | 0 | 0 |
| Mbpp/251 | yes | 1 | 0 | 0 | 0 |
| Mbpp/278 | yes | 0 | 0 | 0 | 0 |
| Mbpp/310 | yes | 0 | 0 | 0 | 0 |
| Mbpp/419 | yes | 1 | 0 | 1 | 1 |
| Mbpp/439 | yes | 1 | 0 | 1 | 0 |
| Mbpp/450 | yes | 1 | 0 | 1 | 0 |
| Mbpp/468 | no | 0 | 0 | 0 | 0 |
| Mbpp/735 | no | 0 | 0 | 0 | 0 |

The full observed replay reproduces the original source-answer correctness pattern on all14 tasks:5 correct remains5. No new full-cohort accuracy gain is established. Half replay retains4 of those5 successes, losing Mbpp/251. That single discordant pair is insufficient to choose a universally safe truncation threshold or claim80% of reasoning information is retained.

The six originally incomplete traces now yield six parseable answers when forcibly closed, but **0/6 correct** under observed replay. Thus fixing answer extraction alone did not rescue this batch; it does not prove that additional generation or another intervention cannot help. On Mbpp/777, no-trace succeeds while all trace/filler conditions fail. A later, unplanned union diagnostic finds6/14 tasks solved by at least one arm. That is candidate-oracle availability, not a deployable selection rule or a new78/100 system result.

## Uncertainty and critique

Frozen task-bootstrap intervals for observed-minus-control: filler[7.14,50.00]pp; no-trace[0.00,57.14]pp (5 wins,1 loss); half[0.00,21.43]pp (1 win,0 losses). These are exploratory resampling intervals over only14 exposed tasks, not confirmation. The primary contrast has only **four discordant pairs**. A separately labeled post-hoc exact two-sided sign diagnostic is0.125, illustrating the limited discrete evidence despite the positive bootstrap lower endpoint. Neither quantity licenses a general effect or a new confirmatory p-value.

The first closure boundary excludes source final answers, but reasoning may itself contain useful code or answer hints. Filler changes naturalness and semantic content together. Forced closure, text-token reconstruction and fresh answer RNG differ from original generation; the no-trace anchor is a custom forced-answer prompt, not a repeat of the historical iid sampler. Equal token-ID counts do not establish equal serial compute. One answer seed per task leaves sampling variability unresolved. Correct execution on benchmark tests is an operational oracle, not exhaustive semantic proof.

Independent saved-artifact checks verify source/input/score hashes, all56 code hashes and frozen decisions, equal observed/filler prompt lengths, common task seeds, costs and the source-to-replay outcome comparison.46 contract tests pass. The comparison uses no new reserve, confirmation or external task labels.

## Next decision

Continue the mechanism track with validated meaning-preserving paraphrases and single-fact error interventions on exposed development. First freeze edit rules and inspect edits without correctness-based selection; use these controls to challenge the explanation that filler merely creates an unnatural context. Additional fixed answer seeds can assess within-task stability but do not increase the independent task count. Do not promote the post-hoc union into a claimed policy improvement or choose truncation fractions from one lost task.

External replication remains needed for a stronger claim; provider access was still absent at this run's standard token check. Reserve78 remains sealed. This batch completes the first four context conditions, not the entire P1 intervention program. No next generation batch is automatically launched from these outcomes.

Reproduce from saved artifacts: `python scripts/trace_replay.py analyze`, then `python runs/mbpp-trace-replay-development-20261004/audit_results.py`. Neither command executes generated code or launches model inference.
