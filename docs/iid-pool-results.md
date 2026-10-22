# Budget-matched iid pool on BigCodeBench-Hard development48

Qwen3-4B BF16. Each task gets independent nonthinking samples until 4096 output tokens or 32 calls are spent; three visible-only, non-executing selectors pick one answer. Anchors are the cached October15 reasoning (`original`) and single-shot nonthinking (`no_trace`) outcomes. Adaptive exposed development evidence, not independent confirmation.

| Arm | Success | Failure | Unknown | Full48 accuracy bounds |
| --- | ---: | ---: | ---: | --- |
| original | 4 | 43 | 1 | 8.33% to 10.42% |
| no_trace | 12 | 35 | 1 | 25.00% to 27.08% |
| s1_first_eligible | 12 | 35 | 1 | 25.00% to 27.08% |
| s2_ast_cluster | 12 | 35 | 1 | 25.00% to 27.08% |
| s3_seeded_random | 11 | 36 | 1 | 22.92% to 25.00% |
| pool_oracle (diagnostic, not a selected accuracy) | 18 | 29 | 1 | 37.50% to 39.58% |

## original_minus_s2_ast_cluster (primary)

2 known wins, 10 known losses among 47 known pairs. Full48 identification bounds: -18.75 to -14.58 percentage points; these are not confidence intervals.

Rows are original; columns are s2_ast_cluster.

| Outcome | success | failure | unknown |
| --- | ---: | ---: | ---: |
| success | 2 | 2 | 0 |
| failure | 10 | 33 | 0 |
| unknown | 0 | 0 | 1 |

## original_minus_s1_first_eligible (secondary)

2 known wins, 10 known losses among 47 known pairs. Full48 identification bounds: -18.75 to -14.58 percentage points; these are not confidence intervals.

Rows are original; columns are s1_first_eligible.

| Outcome | success | failure | unknown |
| --- | ---: | ---: | ---: |
| success | 2 | 2 | 0 |
| failure | 10 | 33 | 0 |
| unknown | 0 | 0 | 1 |

## original_minus_s3_seeded_random (secondary)

2 known wins, 9 known losses among 47 known pairs. Full48 identification bounds: -16.67 to -12.50 percentage points; these are not confidence intervals.

Rows are original; columns are s3_seeded_random.

| Outcome | success | failure | unknown |
| --- | ---: | ---: | ---: |
| success | 2 | 2 | 0 |
| failure | 9 | 34 | 0 |
| unknown | 0 | 0 | 1 |

## no_trace_minus_s2_ast_cluster (secondary)

2 known wins, 2 known losses among 47 known pairs. Full48 identification bounds: -2.08 to 2.08 percentage points; these are not confidence intervals.

Rows are no_trace; columns are s2_ast_cluster.

| Outcome | success | failure | unknown |
| --- | ---: | ---: | ---: |
| success | 10 | 2 | 0 |
| failure | 2 | 33 | 0 |
| unknown | 0 | 0 | 1 |

## Cost

| Source | Calls | Input tokens | Output tokens | Recorded model seconds |
| --- | ---: | ---: | ---: | ---: |
| cached_parent_index0 | 33 | 14669 | 15194 | 654.1 |
| prior_interrupted_run | 64 | 26180 | 28167 | 43343.1 |
| new_c1 | 406 | 154894 | 153247 | 7655.1 |
| pool total | 503 | 195743 | 196608 | 51652.3 |
| anchor original | 48 | 19859 | 176694 | 10810.2 |
| anchor no_trace | 48 | 20051 | 21520 | 918.6 |

Pool: 48 of 48 pools complete; samples per task 6 to 18 (median 10). Prior-run model seconds include 1 call(s) stretched by host sleep; excluding them the pool used 9444.8 recorded model seconds. Prefill plus decode tokens: 392351. Scoring: 436 recorded programs, 1663.8 summed driver seconds over 8 batches.

Equal output-token ceilings are not equal compute: the pool re-prefills the prompt on every call, while reasoning decodes one long sequence. Pool-oracle coverage says whether any candidate passes; it is not reachable by a non-executing selector. Reference 657 stays invalid and unknown; anchors are reused exactly and not rescored. Final100, reserve78 and confirmation180 remain untouched.

[Scoring workflow](https://github.com/WesleyJunweiSu/codegen-verifier-study/actions/runs/39197286956), source `a8cc414d7536ac557c34992714f1af3d9da69603`. 564 imported raw files were audited without executing task code on the host.
