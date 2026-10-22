# Execution-evidence selectors on the fixed c1 iid pool

BigCodeBench-Hard development48, Qwen3-4B pool from `bigcode-iid-pool-20261018-c1` (no new generation). E1 keeps candidates matching the most public docstring examples, then votes by behaviour on those examples; E2 votes by behaviour only; both fall back to the sealed S2 rule. Adaptive exposed development evidence.

| Arm | Success | Failure | Unknown |
| --- | ---: | ---: | ---: |
| original | 4 | 43 | 1 |
| no_trace | 12 | 35 | 1 |
| reserved | 11 | 34 | 3 |
| s2_ast_cluster | 12 | 35 | 1 |
| e1_examples_then_behaviour | 13 | 34 | 1 |
| e2_behaviour_only | 12 | 35 | 1 |
| pool_oracle | 18 | 29 | 1 |

## e1_examples_then_behaviour_minus_s2_ast_cluster (primary)

2 known wins, 1 known losses among 47 known pairs. Full48 identification bounds: 0.00 to 4.17 percentage points.

## e2_behaviour_only_minus_s2_ast_cluster (secondary)

1 known wins, 1 known losses among 47 known pairs. Full48 identification bounds: -2.08 to 2.08 percentage points.

## e1_examples_then_behaviour_minus_original (secondary)

11 known wins, 2 known losses among 47 known pairs. Full48 identification bounds: 16.67 to 20.83 percentage points.

## e1_examples_then_behaviour_minus_no_trace (secondary)

4 known wins, 3 known losses among 47 known pairs. Full48 identification bounds: 0.00 to 4.17 percentage points.

## e1_examples_then_behaviour_minus_reserved (exploratory)

7 known wins, 5 known losses among 45 known pairs. Full48 identification bounds: -2.08 to 6.25 percentage points.

## Diagnostics

Probed 389 of 393 unique programs. Probes split the pool into more than one behaviour on 21 tasks; at least one expected output matched on 20 tasks. E1 differs from S2 on 7 tasks, E2 on 5. Missing batches: none.

Decision under the card's frozen rule: **null**.
