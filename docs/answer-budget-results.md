# Answer budget reservation: external development results

This is an adaptive comparison on the same48 previously exposed BigCodeBench-Hard v0.1.4 development tasks with Qwen3-4B BF16. It is not an independent replication or a compute-matched comparison. Final100 and MBPP reserve78 remain protected.

The intervention reserves3072 generated tokens for a reasoning prefix and1024 for an answer continuation; controls are original thinking and single-shot no-trace, each capped4096. Prefix re-prefill, an injected closing delimiter when needed, and stage2 RNG reset are bundled treatment factors.

| Arm | Success | Failure | Unknown | Full48 accuracy bounds (%) | Selected answers |
| --- | ---: | ---: | ---: | --- | ---: |
| original | 4 | 43 | 1 | [8.33, 10.42] | 12 |
| no_trace | 12 | 35 | 1 | [25.00, 27.08] | 48 |
| reserved | 11 | 34 | 3 | [22.92, 29.17] | 44 |

Bounds retain every enrolled task and allow each unknown outcome to be either correct or incorrect. They are identification bounds, not confidence intervals; unknowns are not silently counted as failures.

All 48 scoring rows were received. The remaining unknowns have three distinct causes: BigCodeBench/657 has an invalid reference evaluation, affecting all three arms; BigCodeBench/509 lost its reserved-answer generation during the host interruption; and the reserved candidate for BigCodeBench/1039 had an evaluator child exit with code -9 after 31.585 seconds. The last case is not a normal 240-second deadline, and its underlying cause is unestablished. The frozen classifier therefore retains it as unknown, without a retry or an unsupported OOM/model-error attribution.

## Primary: reserved versus original

There are7 known wins and0 known losses across45 pairs with both outcomes observed. The full48 paired accuracy-difference bounds are[12.50, 20.83] percentage points.

Rows are reserved outcomes; columns areoriginal outcomes.

| Reserved outcome | Control success | Control failure | Control unknown |
| --- | ---: | ---: | ---: |
| success | 4 | 7 | 0 |
| failure | 0 | 34 | 0 |
| unknown | 0 | 2 | 1 |

The observed development gain remains positive for every assignment of the retained unknown outcomes. This does not establish generalization or a pure mechanism effect.

Frozen paired task bootstrap:10000 draws, seed20261015. Lower-endpoint95% sensitivity[2.08, 25.00] pp; upper-endpoint95% sensitivity[10.42, 33.33] pp. These endpoint intervals do not establish confidence-set coverage under unknown outcomes.

## Secondary: reserved versus no_trace

There are6 known wins and7 known losses across45 pairs with both outcomes observed. The full48 paired accuracy-difference bounds are[-4.17, 4.17] percentage points.

Rows are reserved outcomes; columns areno_trace outcomes.

| Reserved outcome | Control success | Control failure | Control unknown |
| --- | ---: | ---: | ---: |
| success | 5 | 6 | 0 |
| failure | 7 | 27 | 0 |
| unknown | 0 | 2 | 1 |

The missingness bounds include zero, so a positive full-cohort difference is not established. The known-pair win/loss counts remain descriptive.

Frozen paired task bootstrap:10000 draws, seed20261015. Lower-endpoint95% sensitivity[-18.75, 10.42] pp; upper-endpoint95% sensitivity[-12.50, 20.83] pp. These endpoint intervals do not establish confidence-set coverage under unknown outcomes.

## Execution and costs

Generation status:complete_with_interruption. There are126 recorded new calls plus one interrupted reserved-answer attempt. Original31 records remain immutable; recovery adds95 records without retrying BigCodeBench/509. Its reserved outcome remains unknown unless invalid reference independently makes all arms unknown.

Observed new output:222402 tokens; lost-call output is bounded0..1024, giving222402..223426 new output tokens. Recorded new inputs:187824 tokens, plus3610 inputs charged for the interrupted call. The65 reused controls consumed136070 output tokens; cached cost is additional shared evidence, not free or a new replication. The prior excluded451-token parent call stays charged to the parent run.

Recorded new model time:15986.125 seconds; interrupted-call runtime is unobserved. Recovery session:12716.500 seconds. Original-start-to-generation-end elapsed time including downtime:20221.404 seconds, within the unchanged absolute eight-hour deadline. Native scoring recorded150 programs, with675.028 seconds across completed driver summaries; incomplete batches:[]. These sums are not billed wall time. No paid GPU/API was used; Actions dollar charges were not measured.

Reserved prefixes:48 recorded,9 natural closures; answer continuations:47, of which38 used forced closure. Completion subgroups are descriptive and cannot establish a content/faithfulness mechanism.

## Evidence and limits

All four artifact archives were checked against214 imported raw files. Candidate/reference/test hashes, source commit, first-attempt job metadata, isolated container settings, package-pin audit and outcome classifications were checked from saved records. No task program was executed on the host. The same-project audit and diagnostic observer are not independent or adversarially tamper-proof.

[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/38788380358), source`7654782f80350a27bda3f88281acd0f56712180d`. Full per-task outcomes and costs are in`runs/bigcode-answer-budget-20261015/development-task-matrix.json`,`development-analysis.json`,`scoring-cost.json` and`result-audit.json`.

The2024 benchmark is not established contamination-free. Cached and new latencies come from different dates. Single-shot no-trace is not best-of-N; the planned equal-budget independent-sampling question remains unresolved. No protected evaluation is released by this result.
